"""Upcoming trade schedule for the Treasury calendar sleeve (research tool, places no orders).

    uv run python -m horizon_trader.diversifiers.treasury_calendar [--months 12] [--etf IEF]

The sleeve holds the ETF (1x equity) in the union of two windows, both entered and exited with
market-on-close orders:
  month-end   the month's last 2 sessions: buy at the close of T-2, sell at the close of T
              (research/diversifiers/month_end_treasuries, a candidate)
  FOMC        sessions t-1..t+1 around each scheduled statement t: buy at the close of t-2, sell
              at the close of t+1 (research/diversifiers/fomc_bonds, a candidate)
Overlapping or touching windows are merged into one holding period. FOMC dates come from
fomc_dates.csv (history) and fomc_dates_future.csv (scheduled/tentative; meetings with no policy
decision, status no_decision, are skipped: the Fed's 2027 calendar revised on 2026-11-12 makes
October 26-27 a strategy-only meeting); sessions use the
repo's NYSE holiday list (ops.jobs.NYSE_HOLIDAYS), which must cover the requested months.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd

from horizon_trader.config import REPO_ROOT

FOMC_DIR = REPO_ROOT / "research" / "diversifiers" / "fomc_bonds"


def sessions(start: date, end: date) -> pd.DatetimeIndex:
    from horizon_trader.ops.jobs import NYSE_HOLIDAYS

    days, d = [], start
    while d <= end:
        if d.weekday() < 5 and d not in NYSE_HOLIDAYS:
            days.append(pd.Timestamp(d))
        d += timedelta(days=1)
    return pd.DatetimeIndex(days)


def fomc_dates() -> pd.DataFrame:
    hist = pd.read_csv(FOMC_DIR / "fomc_dates.csv", parse_dates=["date"]).assign(status="held")
    fut = pd.read_csv(FOMC_DIR / "fomc_dates_future.csv", parse_dates=["date"])
    out = pd.concat([hist, fut]).drop_duplicates("date", keep="last")
    out = out[out["status"] != "no_decision"]
    return out.sort_values("date").reset_index(drop=True)


def holding_days(s: pd.DatetimeIndex, fomc: pd.Series) -> pd.DataFrame:
    """Per session: held? and why (return earned over that session, entered at the prior close)."""
    month = s.to_period("M")
    left = pd.Series(1, index=s).groupby(month).cumcount(ascending=False).to_numpy()
    why = pd.Series("", index=s)
    why[left < 2] = "month-end"
    for t in pd.DatetimeIndex(fomc):
        i = s.searchsorted(t)
        if i < len(s) and s[i] == t:
            for j in range(max(i - 1, 0), min(i + 2, len(s))):
                why.iloc[j] = "FOMC" if not why.iloc[j] else why.iloc[j] + "+FOMC"
    return pd.DataFrame({"held": why != "", "why": why})


def schedule(start: date, months: int = 12) -> pd.DataFrame:
    """Merged holding periods starting after `start`: entry close, exit close, sessions, reason."""
    end = (pd.Timestamp(start) + pd.DateOffset(months=months)).date()
    # pad so month-end counting and t-1 windows are right at both edges
    s = sessions(start - timedelta(days=10), end + timedelta(days=40))
    f = fomc_dates()
    h = holding_days(s, f["date"])
    rows, i = [], 0
    while i < len(s):
        if not h["held"].iat[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(s) and h["held"].iat[j + 1]:
            j += 1
        entry, exit_ = s[i - 1] if i > 0 else None, s[j]
        reasons = sorted({r for x in h["why"].iloc[i : j + 1] for r in x.split("+")})
        tentative = any(
            f.loc[f["date"].between(s[i], s[j] + pd.Timedelta(days=3)), "status"] == "tentative"
        )
        if entry is not None and pd.Timestamp(start) <= entry <= pd.Timestamp(end):
            rows.append(
                {
                    "buy at close": entry.date(),
                    "sell at close": exit_.date(),
                    "sessions held": j - i + 1,
                    "why": " + ".join(reasons),
                    "FOMC date tentative": tentative,
                }
            )
        i = j + 1
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--etf", default="IEF")
    p.add_argument("--start", default=str(date.today()))
    args = p.parse_args()
    sched = schedule(date.fromisoformat(args.start), args.months)
    print(f"Treasury calendar sleeve ({args.etf}, 1x equity, MOC orders), from {args.start}:")
    print(sched.to_string(index=False))
    print(
        f"{len(sched)} round trips, {sched['sessions held'].sum()} sessions held "
        f"(~{sched['sessions held'].sum() / max(args.months, 1) * 12:.0f} a year)"
    )


if __name__ == "__main__":
    main()
