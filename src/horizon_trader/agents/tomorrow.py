"""Code-computed facts about the NEXT session, for journal v2 (no LLM, nothing after `now`).

Three blocks, rendered into the v2 packet:
  intraday   today's path so far for SPY/QQQ: gap, move since the open, range position, VWAP
  calendar   the next session: weekday, holiday/weekend ahead, turn of month, FOMC, monthly
             options expiry, early close, likely jobs report
  base rates next-session up-rate and mean return in history under today's conditions (today's
             move so far, VIX level, the calendar flags), with the since-2015 subsample, so
             the forecasters can weigh news against what usually happens

The base rates are deliberately simple and overlapping; they are context, not a model. Each row
uses closes up to day t to describe day t and the return from t's close to t+1's close.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import numpy as np
import pandas as pd

RET_BUCKETS = [-np.inf, -2.0, -1.0, -0.25, 0.25, 1.0, 2.0, np.inf]  # today's move, %
VIX_BUCKETS = [0, 15, 20, 25, 30, np.inf]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
RECENT = "2015-01-01"


# ---------------------------------------------------------------- calendar


def next_session(day: date, holidays: Iterable[date]) -> date:
    hol = set(holidays)
    d = day + timedelta(days=1)
    while d.weekday() >= 5 or d in hol:
        d += timedelta(days=1)
    return d


def third_friday(year: int, month: int) -> date:
    d = date(year, month, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def calendar_facts(today: date, holidays: Iterable[date], early_closes: Iterable[date],
                   fomc: Iterable[date]) -> dict:  # fmt: skip
    hol, early, fed = set(holidays), set(early_closes), set(fomc)
    nxt = next_session(today, hol)
    after = next_session(nxt, hol)
    weekday_closures = int(np.busday_count(nxt + timedelta(days=1), after))
    month_sessions = [d for d in pd.bdate_range(nxt.replace(day=1), nxt + timedelta(days=40)).date
                      if d not in hol]  # fmt: skip
    this_month = [d for d in month_sessions if d.month == nxt.month]
    pos_from_start = this_month.index(nxt) + 1
    pos_from_end = len(this_month) - this_month.index(nxt)
    return {
        "today": today.isoformat(),
        "next_session": nxt.isoformat(),
        "next_weekday": WEEKDAYS[nxt.weekday()],
        "calendar_days_to_next": (nxt - today).days,
        "next_is_pre_holiday": weekday_closures > 0,
        "next_is_early_close": nxt in early,
        "next_turn_of_month": pos_from_end == 1 or pos_from_start <= 3,
        "next_session_of_month": f"{pos_from_start} of {len(this_month)}",
        "fomc_today": today in fed,
        "fomc_next": nxt in fed,
        "next_is_monthly_opex": nxt == third_friday(nxt.year, nxt.month),
        "next_likely_jobs_report": nxt.weekday() == 4 and nxt.day <= 7,
    }


# ---------------------------------------------------------------- intraday


def intraday_facts(bars: pd.DataFrame, prev_close: float) -> dict | None:
    """`bars`: today's regular-session 1-minute bars (open, high, low, close, volume)."""
    if bars is None or bars.empty or not prev_close:
        return None
    o, last = float(bars["open"].iloc[0]), float(bars["close"].iloc[-1])
    hi, lo = float(bars["high"].max()), float(bars["low"].min())
    typical = (bars["high"] + bars["low"] + bars["close"]) / 3
    vol = bars["volume"].clip(lower=0)
    vwap = float((typical * vol).sum() / vol.sum()) if vol.sum() > 0 else float(typical.mean())
    return {
        "prev_close": prev_close, "open": o, "last": last,
        "gap_pct": (o / prev_close - 1) * 100,
        "since_open_pct": (last / o - 1) * 100,
        "today_pct": (last / prev_close - 1) * 100,
        "range_position": (last - lo) / (hi - lo) if hi > lo else 0.5,
        "vs_vwap_pct": (last / vwap - 1) * 100,
        "high": hi, "low": lo, "minutes": len(bars),
    }  # fmt: skip


# ---------------------------------------------------------------- base rates


def session_flags(index: pd.DatetimeIndex, fomc: Iterable[date]) -> pd.DataFrame:
    """Per session t, flags describing session t+1 (the one a forecast made on t is about)."""
    s = pd.DatetimeIndex(index).normalize()
    nxt = pd.Series(s[1:].append(pd.DatetimeIndex([pd.NaT])), index=s)
    after = pd.Series(s[2:].append(pd.DatetimeIndex([pd.NaT, pd.NaT])), index=s)
    month = s.to_period("M")
    from_end = pd.Series(1, index=s).groupby(month).cumcount(ascending=False).to_numpy() + 1
    from_start = pd.Series(1, index=s).groupby(month).cumcount().to_numpy() + 1
    tom = pd.Series((from_end == 1) | (from_start <= 3), index=s)
    fed = {pd.Timestamp(d) for d in fomc}
    rows = []
    for t in s:
        n, a = nxt[t], after[t]
        if pd.isna(n):
            rows.append({"pre_holiday": np.nan, "turn_of_month": np.nan, "fomc": np.nan,
                         "weekday": np.nan})  # fmt: skip
            continue
        gap = np.busday_count((n + pd.Timedelta(days=1)).date(), a.date()) if not pd.isna(a) else 0
        rows.append({"pre_holiday": gap > 0, "turn_of_month": bool(tom[n]), "fomc": n in fed,
                     "weekday": n.weekday()})  # fmt: skip
    return pd.DataFrame(rows, index=s)


def base_rates(close: pd.Series, vix: pd.Series, fomc: Iterable[date], *, today_pct: float | None,
               vix_now: float | None, cal: dict) -> pd.DataFrame:  # fmt: skip
    """Rows: condition, n, up %, mean %, and the same since 2015. `close`/`vix` end before today.
    Conditions mirror today's: today's move bucket, VIX bucket, the next session's flags."""
    close = close.dropna()
    ret_t = close.pct_change() * 100
    fwd = (close.shift(-1) / close - 1) * 100
    df = pd.DataFrame({"ret_t": ret_t, "fwd": fwd, "vix": vix.reindex(close.index)}).dropna(
        subset=["fwd"]
    )
    flags = session_flags(close.index, fomc).reindex(df.index)
    df = df.join(flags)
    conds: list[tuple[str, pd.Series]] = [("all days", pd.Series(True, index=df.index))]
    if today_pct is not None:
        b = pd.cut(pd.Series([today_pct]), RET_BUCKETS).iloc[0]
        conds.append((f"today's move in {_fmt(b)}%", pd.cut(df["ret_t"], RET_BUCKETS) == b))
    if vix_now is not None:
        b = pd.cut(pd.Series([vix_now]), VIX_BUCKETS).iloc[0]
        conds.append((f"VIX in {_fmt(b)}", pd.cut(df["vix"], VIX_BUCKETS) == b))
    if today_pct is not None and vix_now is not None:
        conds.append(("both of the above", conds[-1][1] & conds[-2][1]))
    wd = WEEKDAYS.index(cal["next_weekday"])
    conds.append((f"next session is a {cal['next_weekday']}", df["weekday"] == wd))
    if cal["next_is_pre_holiday"]:
        conds.append(("next session is the last before a holiday", df["pre_holiday"] == True))  # noqa: E712
    if cal["next_turn_of_month"]:
        conds.append(("next session is turn of month (last / first 3)",
                      df["turn_of_month"] == True))  # noqa: E712  # fmt: skip
    if cal["fomc_next"]:
        conds.append(("next session has an FOMC statement (2002+)", df["fomc"] == True))  # noqa: E712
    rows = []
    for name, mask in conds:
        sub = df.loc[mask.fillna(False).astype(bool), "fwd"]
        rec = sub[sub.index >= RECENT]
        rows.append({
            "condition": name, "n": len(sub),
            "up %": 100 * (sub > 0).mean() if len(sub) else np.nan,
            "mean %": sub.mean() if len(sub) else np.nan,
            "n since 2015": len(rec),
            "up % since 2015": 100 * (rec > 0).mean() if len(rec) else np.nan,
        })  # fmt: skip
    return pd.DataFrame(rows)


def _fmt(interval) -> str:
    lo, hi = interval.left, interval.right
    if np.isinf(lo):
        return f"(below {hi:g}]"
    if np.isinf(hi):
        return f"(above {lo:g})"
    return f"({lo:g}, {hi:g}]"


# ---------------------------------------------------------------- rendering


def render(cal: dict, intraday: dict[str, dict | None], rates: dict[str, pd.DataFrame]) -> str:
    lines = ["# Tomorrow facts (computed by code)", ""]
    nxt = cal["next_session"]
    away = cal["calendar_days_to_next"]
    flags = [f"next session {nxt} ({cal['next_weekday']}, {away} calendar day(s) away; "
             f"session {cal['next_session_of_month']} of its month)"]  # fmt: skip
    for key, text in (("next_is_pre_holiday", "it is the last session before a market holiday"),
                      ("next_is_early_close", "it closes early (13:00 ET)"),
                      ("next_turn_of_month", "it is in the turn-of-month window"),
                      ("fomc_today", "an FOMC statement was today"),
                      ("fomc_next", "an FOMC statement is due that day (14:00 ET)"),
                      ("next_is_monthly_opex", "it is monthly options expiry"),
                      ("next_likely_jobs_report",
                       "likely jobs-report day (first Friday; check)")):  # fmt: skip
        if cal.get(key):
            flags.append(text)
    lines += ["## Calendar", "- " + "\n- ".join(flags), "", "## Today so far"]
    for sym, f in intraday.items():
        if f is None:
            lines.append(f"- {sym}: no intraday bars")
            continue
        lines.append(
            f"- {sym}: {f['today_pct']:+.2f}% vs yesterday's close (gap {f['gap_pct']:+.2f}%, "
            f"{f['since_open_pct']:+.2f}% since the open), at {f['range_position']:.0%} of "
            f"today's range, {f['vs_vwap_pct']:+.2f}% vs VWAP ({f['minutes']} minutes)"
        )
    lines += ["", "## Next-session base rates (close to next close, history)",
              "Weak, overlapping and well known; context, not a forecast.", ""]  # fmt: skip
    for sym, t in rates.items():
        lines += [f"### {sym}",
                  "| condition | n | up % | mean % | n since 2015 | up % since 2015 |",
                  "|---|---|---|---|---|---|"]  # fmt: skip
        for r in t.itertuples(index=False):
            lines.append(f"| {r.condition} | {r.n} | {r[2]:.1f} | {r[3]:+.3f} | {r[4]} | "
                         f"{r[5]:.1f} |")  # fmt: skip
        lines.append("")
    return "\n".join(lines)
