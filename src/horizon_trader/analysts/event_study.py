"""Do sell-side analysts' rating changes and price targets predict returns?

    uv run python -m horizon_trader.analysts.event_study [--save]

Rules, written before any result: research/analyst_ratings/protocol.md. Point-in-time top 200
by market cap, Dec 2021 to the end of the data; Yahoo's analyst history (archive.py), Massive
daily prices (split-adjusted, price only). --save writes the tables to
research/analyst_ratings/tables/*.csv.

  reaction  last close before the timestamp -> the next regular open (mostly not gettable)
  drift     that open -> the close 1 / 5 / 20 / 60 trading days later (what a follower gets)
  vs EW     minus the equal-weight top 200 of the same month-end over the same window
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.analysts import archive
from horizon_trader.backtest import megacap as M
from horizon_trader.datasources import massive, massive_ref
from horizon_trader.intraday import features as F
from horizon_trader.social.event_study import clustered_t

TZ = archive.TZ
START = pd.Timestamp("2021-12-01", tz=TZ)
PRICE_START = date(2021, 11, 1)
FIRST_FORMATION = pd.Timestamp("2022-11-30")
HORIZONS = (1, 5, 20, 60)
TEST_H = 20
MIN_FIRMS = 3
TARGET_WINDOW = pd.Timedelta(days=365)
YEAR = 252
SANE = (0.2, 5.0)  # target / issue-day close outside this = data error
LUCK_START = pd.Timestamp("2025-12-31")
LUCK_LINE = 0.40
OUT = Path(__file__).resolve().parents[3] / "research" / "analyst_ratings" / "tables"


# ---------------------------------------------------------------- prices


def load_prices(uni: pd.DataFrame) -> dict:
    """Ticker panels (unadjusted close/open, split factor, adjusted close/open)."""
    days = [d for d in massive.local_days("day") if d >= PRICE_START]
    panels = F.load_daily_panels(days, set(uni["ticker"]) | {"SPY"})
    factor = F.split_factors(
        panels["close"].index, panels["close"].columns, massive_ref.load_splits()
    )
    return {
        "close": panels["close"],
        "factor": factor,
        "adj": panels["close"] * factor,
        "adj_open": panels["open"] * factor,
    }


def cik_segments(uni: pd.DataFrame, px: dict, current: dict[str, str]) -> dict[str, list]:
    """Each company's price history as (ticker, first day, last day) pieces: its current
    symbol, preceded by an older symbol that stopped trading (a rename such as FISV -> FI).
    The current symbol is used only after the old one's last day, so a symbol that belonged
    to another security before (BNY was a muni fund until BK took it) never leaks in. Another
    share class that still trades (GOOG next to GOOGL) is not a rename and is ignored."""
    close, adj, opn = px["close"], px["adj"], px["adj_open"]
    end = close.index[-1]
    out = {}
    for cik, g in uni.groupby("cik"):
        base = current[cik]
        pieces = [(base, None, None)]
        olds = [t for t in g.sort_values("date")["ticker"].unique() if t != base]
        for old in olds:
            s = close[old].dropna() if old in close else pd.Series(dtype=float)
            if s.empty or s.index[-1] >= end - pd.Timedelta(days=30) or base not in close:
                continue
            last = s.index[-1]
            after = close[base].dropna()
            after = after[after.index > last]
            if after.empty:
                continue
            gap = opn.at[after.index[0], base] / adj.at[last, old]
            if not 0.75 < gap < 1.33:  # not the same company's price: don't splice
                print(f"  not splicing {old} -> {base}: price jump x{gap:.2f}")
                continue
            pieces = [(old, None, last), (base, after.index[0], None)]
        out[cik] = pieces
    return out


def cik_panel(panel: pd.DataFrame, segs: dict[str, list]) -> pd.DataFrame:
    cols = {}
    for cik, pieces in segs.items():
        s = pd.Series(np.nan, index=panel.index)
        for t, a, b in pieces:
            if t not in panel:
                continue
            m = np.ones(len(panel), bool)
            if a is not None:
                m &= panel.index >= a
            if b is not None:
                m &= panel.index <= b
            s[m] = panel[t].to_numpy()[m]
        cols[cik] = s
    return pd.DataFrame(cols, index=panel.index)


def company_prices(uni: pd.DataFrame, px: dict, current: dict[str, str]) -> dict:
    segs = cik_segments(uni, px, current)
    return {k: cik_panel(px[k], segs) for k in ("close", "factor", "adj", "adj_open")}


# ---------------------------------------------------------------- timing and events


def session_rows(ts: pd.Series, days: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """(entry row, previous-close row) for each timestamp: the entry is the first regular open
    after it, the previous close the last 16:00 close at or before it. Pre-market Tuesday ->
    (Tue, Mon); during Tuesday's session -> (Wed, Mon); after Tuesday's close -> (Wed, Tue)."""
    opens = pd.DatetimeIndex([F.session_open(d.date()) for d in days])
    closes = opens + pd.Timedelta(hours=6.5)
    t = pd.DatetimeIndex(ts)
    entry = opens.searchsorted(t, side="right")  # first open strictly after (9:30:00 -> next)
    prev = closes.searchsorted(t, side="right") - 1
    return np.asarray(entry), np.asarray(prev)


def month_end_before(ts: pd.Series, ends: list[pd.Timestamp]) -> pd.Series:
    """The last universe month-end strictly before each timestamp's New York date."""
    d = ts.dt.tz_localize(None).dt.normalize()
    e = pd.DatetimeIndex(ends)
    i = e.searchsorted(d, side="left") - 1
    out = pd.Series(pd.NaT, index=ts.index, dtype="datetime64[ns]")
    ok = i >= 0
    out[ok] = e[i[ok]]
    return out


def classify(ev: pd.DataFrame) -> pd.Series:
    k = pd.Series(None, index=ev.index, dtype=object)
    k[ev["action"] == "up"] = "upgrade"
    k[ev["action"] == "down"] = "downgrade"
    init = ev["action"] == "init"
    k[init] = "initiation: " + ev.loc[init, "to_bucket"]
    same = ev["action"].isin(["main", "reit"]) & ev["target"].notna() & ev["prior_target"].notna()
    k[same & (ev["target"] > ev["prior_target"])] = "target raise, same rating"
    k[same & (ev["target"] < ev["prior_target"])] = "target cut, same rating"
    return k


def in_universe(ev: pd.DataFrame, uni: pd.DataFrame) -> pd.DataFrame:
    """Keep actions whose company was in the top 200 at the last month-end before them."""
    ends = sorted(uni["date"].unique())
    ev = ev.assign(month_end=month_end_before(ev["ts"], ends))
    members = uni[["date", "cik"]].rename(columns={"date": "month_end"}).assign(member=True)
    ev = ev.merge(members, on=["month_end", "cik"], how="left")
    return ev[ev["member"].fillna(False).astype(bool)].drop(columns="member")


def build_events(actions: pd.DataFrame, uni: pd.DataFrame, cpx: dict) -> pd.DataFrame:
    days = cpx["adj"].index
    ev = actions[actions["ts"] >= START].copy()
    ev = in_universe(ev, uni)
    ev["kind"] = classify(ev)
    ev = ev.dropna(subset=["kind"])
    ev["entry"], ev["prev"] = session_rows(ev["ts"], days)
    ev = ev[(ev["entry"] < len(days)) & (ev["prev"] >= 0)]
    ev["to"] = ev["to_bucket"]
    ev = ev.sort_values("ts").drop_duplicates(["cik", "entry", "kind"], keep="first")
    ev["entry_date"] = days[ev["entry"].to_numpy()]
    return ev.reset_index(drop=True)


# ---------------------------------------------------------------- returns


def _take(panel: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    ok = (rows >= 0) & (rows < len(panel)) & (cols >= 0)
    out = np.full(len(rows), np.nan)
    out[ok] = panel[rows[ok], cols[ok]]
    return out


def ew_universe_returns(
    pairs: pd.DataFrame, uni: pd.DataFrame, px: dict, horizons=HORIZONS
) -> pd.DataFrame:
    """Equal-weight return of a month-end's top 200 (by ticker, delisted names held at their
    last price) from the open of `entry` to the close h-1 days later, for each unique pair."""
    adj = px["adj"].ffill().to_numpy()
    opn = px["adj_open"].to_numpy()
    cols = {t: i for i, t in enumerate(px["adj"].columns)}
    members = {
        d: np.array([cols[t] for t in g["ticker"] if t in cols]) for d, g in uni.groupby("date")
    }
    n = len(adj)
    rows = []
    for me, entry in pairs.itertuples(index=False):
        c = members[me]
        rec = {"month_end": me, "entry": entry}
        for h in horizons:
            end = entry + h - 1
            rec[f"ew_{h}d"] = np.nanmean(adj[end, c] / opn[entry, c] - 1) if end < n else np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def forward_returns(ev: pd.DataFrame, uni: pd.DataFrame, px: dict, cpx: dict) -> pd.DataFrame:
    ev = ev.copy()
    adj = cpx["adj"].ffill().to_numpy()
    opn = cpx["adj_open"].to_numpy()
    ci = cpx["adj"].columns.get_indexer(ev["cik"])
    spy = px["adj"]["SPY"].ffill().to_numpy()
    spy_o = px["adj_open"]["SPY"].to_numpy()
    entry, prev = ev["entry"].to_numpy(), ev["prev"].to_numpy()
    n = len(adj)
    o = _take(opn, entry, ci)
    ev["reaction"] = o / _take(adj, prev, ci) - 1
    ev["reaction_xs_spy"] = ev["reaction"] - (spy_o[entry] / spy[prev] - 1)
    ew = ew_universe_returns(ev[["month_end", "entry"]].drop_duplicates(), uni, px)
    ev = ev.merge(ew, on=["month_end", "entry"], how="left")
    for h in HORIZONS:
        end = entry + h - 1
        ok = end < n
        r = np.where(ok, _take(adj, np.where(ok, end, 0), ci) / o - 1, np.nan)
        s = np.where(ok, spy[np.where(ok, end, 0)] / spy_o[entry] - 1, np.nan)
        ev[f"ret_{h}d"] = r
        ev[f"xs_ew_{h}d"] = r - ev[f"ew_{h}d"]
        ev[f"xs_spy_{h}d"] = r - s
    return ev


def summarize(ev: pd.DataFrame, groups: dict[str, pd.Series]) -> pd.DataFrame:
    week = ev["entry_date"].dt.to_period("W")
    rows = []
    for name, mask in groups.items():
        g = ev[mask]
        react = g["reaction_xs_spy"].dropna()
        rows.append(
            {
                "group": name,
                "window": "reaction (prev close -> entry open)",
                "events": len(react),
                "mean": g["reaction"].mean(),
                "mean vs SPY": react.mean(),
                "t (weekly)": clustered_t(react, week[react.index]),
            }
        )
        for h in HORIZONS:
            xs = g[f"xs_ew_{h}d"].dropna()
            rows.append(
                {
                    "group": name,
                    "window": f"drift {h}d",
                    "events": len(xs),
                    "mean": g[f"ret_{h}d"].mean(),
                    "mean vs SPY": g[f"xs_spy_{h}d"].mean(),
                    "mean vs EW": xs.mean(),
                    "median vs EW": xs.median(),
                    "% beat EW": (xs > 0).mean(),
                    "t (weekly)": clustered_t(xs, week[xs.index]),
                }
            )
    return pd.DataFrame(rows).set_index(["group", "window"])


def by_year(ev: pd.DataFrame, kinds=("upgrade", "downgrade"), h: int = TEST_H) -> pd.DataFrame:
    rows = []
    for k in kinds:
        g = ev[ev["kind"] == k]
        for y, gy in g.groupby(g["entry_date"].dt.year):
            xs = gy[f"xs_ew_{h}d"].dropna()
            week = gy["entry_date"].dt.to_period("W")
            rows.append(
                {
                    "kind": k,
                    "year": y,
                    "events": len(xs),
                    "reaction vs SPY": gy["reaction_xs_spy"].mean(),
                    f"drift {h}d vs EW": xs.mean(),
                    "t (weekly)": clustered_t(xs, week[xs.index]),
                }
            )
    return pd.DataFrame(rows).set_index(["kind", "year"])


# ---------------------------------------------------------------- price targets


def target_table(actions: pd.DataFrame, cpx: dict) -> pd.DataFrame:
    """Every action with a target, priced: issue-day close (the last close at or before the
    timestamp), target in today's share units, and the sanity ratio."""
    tg = actions[actions["target"].notna()].copy()
    days = cpx["adj"].index
    _, prev = session_rows(tg["ts"], days)
    tg["prev"] = prev
    ci = cpx["close"].columns.get_indexer(tg["cik"])
    tg["close_raw"] = _take(cpx["close"].to_numpy(), prev, ci)
    tg["factor"] = _take(cpx["factor"].to_numpy(), prev, ci)
    tg["ratio"] = tg["target"] / tg["close_raw"]
    tg = tg[tg["close_raw"].notna()]  # issued before the first price day: can't be converted
    bad = ~tg["ratio"].between(*SANE)
    tg = tg[~bad].assign(target_adj=lambda d: d["target"] * d["factor"])
    tg.attrs["data_errors"] = int(bad.sum())
    return tg.reset_index(drop=True)


def consensus(tg: pd.DataFrame, month_end: pd.Timestamp, ciks, min_firms: int = MIN_FIRMS):
    """Median of each firm's latest target dated before the month-end day and within the
    prior 365 days, for companies with at least `min_firms` firms."""
    cutoff = pd.Timestamp(month_end).tz_localize(TZ)
    sub = tg[(tg["ts"] < cutoff) & (tg["ts"] >= cutoff - TARGET_WINDOW) & tg["cik"].isin(ciks)]
    latest = sub.sort_values("ts").groupby(["cik", "firm"]).tail(1)
    g = latest.groupby("cik")["target_adj"]
    return g.median()[g.count() >= min_firms]


def period_returns(eq: pd.Series, dates: list[pd.Timestamp]) -> pd.Series:
    marks = [d for d in dates if d in eq.index] + [eq.index[-1]]
    v = eq.loc[marks]
    return (v.shift(-1) / v - 1).iloc[:-1]


def upside_quintiles(tg: pd.DataFrame, uni: pd.DataFrame, px: dict, cpx: dict) -> dict:
    adj = cpx["adj"]
    ends = [d for d in sorted(uni["date"].unique()) if FIRST_FORMATION <= d < adj.index[-1]]
    scheds = {q: {} for q in range(1, 6)}
    covered, full, spread_n = {}, {}, []
    for m in ends:
        g = uni[uni["date"] == m]
        cons = consensus(tg, m, set(g["cik"]))
        up = (cons / adj.loc[m].reindex(cons.index) - 1).dropna()
        if len(up) < 50:
            continue
        q = pd.qcut(up.rank(method="first"), 5, labels=[1, 2, 3, 4, 5])
        for k in range(1, 6):
            scheds[k][m] = pd.Series(1.0, index=q.index[q == k])
        covered[m] = pd.Series(1.0, index=up.index)
        full[m] = pd.Series(1.0, index=[t for t in g["ticker"] if t in px["adj"]])
        spread_n.append(
            {"month_end": m, "names": len(up), "median upside": up.median(),
             "Q5 min upside": up[q == 5].min(), "Q1 max upside": up[q == 1].max()}
        )  # fmt: skip
    rets = cpx["adj"].pct_change(fill_method=None)
    t_rets = px["adj"].pct_change(fill_method=None)
    eq = {f"Q{k} {'(most upside)' if k == 5 else '(least upside)' if k == 1 else ''}".strip():
          M.run_portfolio(rets, s) for k, s in scheds.items()}  # fmt: skip
    eq["EW, companies with a consensus"] = M.run_portfolio(rets, covered)
    eq["EW, all top 200"] = M.run_portfolio(t_rets, full)
    dates = sorted(covered)
    monthly = pd.DataFrame({k: period_returns(v, dates) for k, v in eq.items()})
    return {"equity": eq, "monthly": monthly, "months": pd.DataFrame(spread_n)}


def quintile_table(res: dict) -> pd.DataFrame:
    rows = []
    mon = res["monthly"]
    for name, eq in res["equity"].items():
        r = mon[name]
        years = (eq.index[-1] - eq.index[0]).days / 365.25
        rows.append(
            {
                "portfolio": name,
                "months": len(r),
                "CAGR": eq.iloc[-1] ** (1 / years) - 1,
                "mean monthly": r.mean(),
                "vs EW covered (monthly)": (r - mon["EW, companies with a consensus"]).mean(),
                "Sharpe (monthly, rf=0)": r.mean() / r.std() * np.sqrt(12),
                "max DD": (eq / eq.cummax() - 1).min(),
            }
        )
    out = pd.DataFrame(rows).set_index("portfolio")
    q5 = [c for c in mon if c.startswith("Q5")][0]
    q1 = [c for c in mon if c.startswith("Q1")][0]
    d = mon[q5] - mon[q1]
    out.attrs["spread"] = {
        "Q5 - Q1 mean monthly": d.mean(),
        "t": d.mean() / (d.std() / np.sqrt(len(d))),
        "months Q5 > Q1": (d > 0).mean(),
    }
    return out


def hit_rates(tg: pd.DataFrame, uni: pd.DataFrame, cpx: dict) -> pd.DataFrame:
    """Targets issued on top-200 companies from Dec 2021 with a full year of prices after."""
    t = in_universe(tg[tg["ts"] >= START], uni)
    t = t.sort_values("ts").drop_duplicates(["cik", "firm", "prev"], keep="last")
    adj = cpx["adj"].ffill()
    n = len(adj)
    t = t[t["prev"] + YEAR < n]
    fmax = adj.iloc[::-1].rolling(YEAR, min_periods=1).max().iloc[::-1].shift(-1).to_numpy()
    fmin = adj.iloc[::-1].rolling(YEAR, min_periods=1).min().iloc[::-1].shift(-1).to_numpy()
    A_ = adj.to_numpy()
    ci = adj.columns.get_indexer(t["cik"])
    p0 = _take(A_, t["prev"].to_numpy(), ci)
    p1 = _take(A_, t["prev"].to_numpy() + YEAR, ci)
    hi = _take(fmax, t["prev"].to_numpy(), ci)
    lo = _take(fmin, t["prev"].to_numpy(), ci)
    T = t["target_adj"].to_numpy()
    above = T > p0
    t = t.assign(
        implied=T / p0 - 1,
        realized=p1 / p0 - 1,
        hit=np.where(above, p1 >= T, p1 <= T),
        touched=np.where(above, hi >= T, lo <= T),
        above=above,
    )
    rows = []
    for name, g in [("all targets", t), *((f"rating {b}", t[t["to_bucket"] == b])
                                          for b in ("buy", "hold", "sell"))]:  # fmt: skip
        rows.append(
            {
                "group": name,
                "targets": len(g),
                "% above price": g["above"].mean(),
                "mean implied": g["implied"].mean(),
                "median implied": g["implied"].median(),
                "mean realized 12m": g["realized"].mean(),
                "median realized 12m": g["realized"].median(),
                "% hit at 12m": g["hit"].mean(),
                "% touched within 12m": g["touched"].mean(),
            }
        )
    return pd.DataFrame(rows).set_index("group")


def chase_table(tg: pd.DataFrame, uni: pd.DataFrame, cpx: dict, px: dict) -> pd.DataFrame:
    """Do target changes follow the price? Changes (new != prior) by the stock's return over
    the 20 trading days before, minus SPY's."""
    t = in_universe(tg[(tg["ts"] >= START) & tg["prior_target"].notna()], uni)
    t = t[t["target"] != t["prior_target"]]
    adj = cpx["adj"].ffill().to_numpy()
    spy = px["adj"]["SPY"].ffill().to_numpy()
    prev = t["prev"].to_numpy()
    ci = cpx["adj"].columns.get_indexer(t["cik"])
    ok = prev >= 20
    past = _take(adj, prev, ci) / _take(adj, prev - 20, ci) - 1
    past_spy = np.where(ok, spy[prev] / spy[np.maximum(prev - 20, 0)] - 1, np.nan)
    t = t.assign(past=past - past_spy, change=t["target"] / t["prior_target"] - 1).dropna(
        subset=["past"]
    )
    t["bucket"] = pd.qcut(
        t["past"], 5, labels=["Q1 (fell most)", "Q2", "Q3", "Q4", "Q5 (rose most)"]
    )
    g = t.groupby("bucket", observed=True)
    return pd.DataFrame(
        {
            "changes": g.size(),
            "prior 20d vs SPY (median)": g["past"].median(),
            "% raises": g["change"].apply(lambda s: (s > 0).mean()),
            "mean target change": g["change"].mean(),
        }
    )


def rating_mix(actions: pd.DataFrame, uni: pd.DataFrame, when: pd.Timestamp) -> dict:
    """Each firm's latest rating per top-200 company over the 365 days before `when`."""
    cutoff = pd.Timestamp(when).tz_localize(TZ)
    ends = sorted(uni["date"].unique())
    me = max(d for d in ends if d <= when)
    ciks = set(uni.loc[uni["date"] == me, "cik"])
    a = actions[(actions["ts"] < cutoff) & (actions["ts"] >= cutoff - TARGET_WINDOW)]
    a = a[a["cik"].isin(ciks) & (a["to_bucket"] != "other")]
    latest = a.sort_values("ts").groupby(["cik", "firm"]).tail(1)
    mix = latest["to_bucket"].value_counts(normalize=True)
    return {
        "as of": str(pd.Timestamp(when).date()),
        "ratings": len(latest),
        "firms per company (median)": float(latest.groupby("cik").size().median()),
        **{f"% {b}": float(mix.get(b, 0.0)) for b in ("buy", "hold", "sell")},
    }


# ---------------------------------------------------------------- luck baseline


def luck_pool(uni: pd.DataFrame, px: dict, volatile: bool = False) -> list[str]:
    """The 2025-12-31 top 200, or (volatile=True) its 40 names with the highest daily
    volatility over the year before, a stand-in for a concentrated thematic stock picker."""
    adj = px["adj"]
    names = [t for t in uni.loc[uni["date"] == LUCK_START, "ticker"] if t in adj]
    if not volatile:
        return names
    past = adj.loc[:LUCK_START, names].iloc[-YEAR:].pct_change(fill_method=None)
    return list(past.std().nlargest(40).index)


def luck(names: list[str], px: dict, sizes=(1, 5, 10, 20), n: int = 100_000, seed: int = 0):
    """Random equal-weight portfolios of `names`, bought at the 2025-12-31 close and held to
    the latest close: the spread of outcomes with zero skill."""
    adj = px["adj"].ffill()
    r = (adj.iloc[-1][names] / adj.loc[LUCK_START, names] - 1).dropna().to_numpy()
    rng = np.random.default_rng(seed)
    spy = adj["SPY"].iloc[-1] / adj.at[LUCK_START, "SPY"] - 1
    perm = rng.random((n, len(r))).argsort(axis=1)[:, : max(sizes)]  # random draws, no repeats
    rows = []
    for k in sizes:
        p = r[perm[:, :k]].mean(axis=1)
        rows.append(
            {
                "stocks": k,
                "median": np.median(p),
                "10th pct": np.quantile(p, 0.10),
                "90th pct": np.quantile(p, 0.90),
                f"% above {LUCK_LINE:.0%}": (p > LUCK_LINE).mean(),
                "% beat SPY": (p > spy).mean(),
            }
        )
    out = pd.DataFrame(rows).set_index("stocks")
    out.attrs.update(
        {"from": str(LUCK_START.date()), "to": str(adj.index[-1].date()), "SPY": spy,
         "EW pool": r.mean(), "names": len(r)}
    )  # fmt: skip
    return out


def momentum_ytd(uni: pd.DataFrame, px: dict, n: int = 10) -> pd.Series:
    """ADDED AFTER THE RESULTS (context for the Seeking Alpha question, not a test): a plain
    12-1 momentum top 10 of the top 200, re-formed each month-end from 2025-12-31, gross."""
    from horizon_trader.backtest import winners as W

    adj = px["adj"]
    mom = W.momentum(adj, 252, 21)
    ends = [d for d in sorted(uni["date"].unique()) if LUCK_START <= d < adj.index[-1]]
    sched = {}
    for d in ends:
        names = [t for t in uni.loc[uni["date"] == d, "ticker"] if t in adj]
        sched[d] = pd.Series(1.0, index=mom.loc[d].reindex(names).dropna().nlargest(n).index)
    return M.run_portfolio(adj.pct_change(fill_method=None), sched)


def monthly_t(ev: pd.DataFrame, kind: str, h: int = TEST_H) -> float:
    """ADDED AFTER THE RESULTS: t clustered by entry month instead of week. 20-day windows
    of events in neighbouring weeks overlap, so weekly clusters overstate t somewhat."""
    g = ev[ev["kind"] == kind]
    xs = g[f"xs_ew_{h}d"].dropna()
    return clustered_t(xs, g.loc[xs.index, "entry_date"].dt.to_period("M"))


# ---------------------------------------------------------------- report


def _fmt(df: pd.DataFrame) -> pd.DataFrame:
    out = df.astype(object).copy()
    for c in df.columns:
        if c.startswith("t") and "(" in c or c.startswith("Sharpe") or c.startswith("firms"):
            out[c] = df[c].map(lambda v: "-" if pd.isna(v) else f"{v:.2f}")
        elif c in ("events", "targets", "changes", "months", "names", "ratings"):
            out[c] = df[c].map(lambda v: "-" if pd.isna(v) else f"{v:,.0f}")
        else:
            out[c] = df[c].map(lambda v: "-" if pd.isna(v) else f"{v:+.2%}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--save", action="store_true", help="write tables to research/analyst_ratings")
    args = p.parse_args()
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)

    uni = archive.universe()
    syms = archive.symbols(uni)
    current = dict(zip(syms["cik"], syms["symbol"], strict=True))
    actions = archive.load()
    px = load_prices(uni)
    cpx = company_prices(uni, px, current)
    print(
        f"prices {px['adj'].index[0]:%Y-%m-%d} .. {px['adj'].index[-1]:%Y-%m-%d}; "
        f"actions {actions['ts'].min():%Y-%m-%d} .. {actions['ts'].max():%Y-%m-%d}"
    )

    ev = forward_returns(build_events(actions, uni, cpx), uni, px, cpx)
    print(
        f"{len(ev):,} events on {ev['cik'].nunique()} companies "
        f"({ev['entry_date'].min():%Y-%m-%d} .. {ev['entry_date'].max():%Y-%m-%d})"
    )
    print(ev["kind"].value_counts().to_string(), "\n")

    k = ev["kind"]
    groups = {
        "upgrade": k == "upgrade",
        "  upgrade to buy": (k == "upgrade") & (ev["to"] == "buy"),
        "  upgrade to hold": (k == "upgrade") & (ev["to"] == "hold"),
        "downgrade": k == "downgrade",
        "  downgrade to hold": (k == "downgrade") & (ev["to"] == "hold"),
        "  downgrade to sell": (k == "downgrade") & (ev["to"] == "sell"),
        "initiation: buy": k == "initiation: buy",
        "initiation: hold": k == "initiation: hold",
        "initiation: sell": k == "initiation: sell",
        "target raise, same rating": k == "target raise, same rating",
        "target cut, same rating": k == "target cut, same rating",
    }
    s = summarize(ev, groups)
    print("=== rating changes: reaction and drift ===")
    print(_fmt(s).to_string(), "\n")

    print("=== pre-registered tests 1-2 (20-day drift vs the equal-weight top 200) ===")
    tests = []
    for name, sign in (("upgrade", 1), ("downgrade", -1)):
        row = s.loc[(name, f"drift {TEST_H}d")]
        ok = sign * row["mean vs EW"] > 0 and sign * row["t (weekly)"] > 2
        tests.append({"test": name, "mean vs EW": row["mean vs EW"], "t": row["t (weekly)"],
                      "result": "PASS" if ok else "FAIL"})  # fmt: skip
        print(
            f"  {name:9s}: {row['mean vs EW']:+.2%}, t {row['t (weekly)']:.2f} -> "
            f"{'PASS' if ok else 'FAIL'}   (added after: t by entry month "
            f"{monthly_t(ev, name):.2f})"
        )
    every = ev[f"xs_ew_{TEST_H}d"].dropna()
    print(
        f"  added after: every event kind together drifts {every.mean():+.2%} vs EW over "
        f"{TEST_H}d (median {every.median():+.2%}), the baseline for 'covered and in the news'"
    )
    yr = by_year(ev)
    print("\n=== by year ===")
    print(_fmt(yr).to_string(), "\n")

    tg = target_table(actions, cpx)
    print(
        f"targets priced: {len(tg):,} (target / issue-day close outside {SANE}, dropped: "
        f"{tg.attrs['data_errors']:,})"
    )
    q = upside_quintiles(tg, uni, px, cpx)
    qt = quintile_table(q)
    print("=== pre-registered test 3: consensus target upside quintiles (gross, monthly) ===")
    print(_fmt(qt).to_string())
    sp = qt.attrs["spread"]
    q5 = qt.loc[[i for i in qt.index if i.startswith("Q5")][0]]
    ok3 = sp["Q5 - Q1 mean monthly"] > 0 and sp["t"] > 2 and q5["vs EW covered (monthly)"] > 0
    print(
        f"  Q5 - Q1: {sp['Q5 - Q1 mean monthly']:+.2%}/month, t {sp['t']:.2f}, "
        f"Q5 > Q1 in {sp['months Q5 > Q1']:.0%} of months -> {'PASS' if ok3 else 'FAIL'}"
    )
    tests.append({"test": "target upside Q5-Q1", "mean vs EW": sp["Q5 - Q1 mean monthly"],
                  "t": sp["t"], "result": "PASS" if ok3 else "FAIL"})  # fmt: skip
    mon = q["months"]
    print(
        f"  names per month {mon['names'].median():.0f}; median upside "
        f"{mon['median upside'].median():+.1%} (Q5 floor {mon['Q5 min upside'].median():+.1%}, "
        f"Q1 ceiling {mon['Q1 max upside'].median():+.1%})\n"
    )

    hr = hit_rates(tg, uni, cpx)
    print("=== price targets: did they come true within 12 months? ===")
    print(_fmt(hr).to_string(), "\n")

    ch = chase_table(tg, uni, cpx, px)
    print("=== do targets chase the price? (changes by prior 20-day return vs SPY) ===")
    print(_fmt(ch).to_string(), "\n")

    mixes = pd.DataFrame(
        [rating_mix(actions, uni, pd.Timestamp(d)) for d in ("2022-12-01", "2026-11-13")]
    ).set_index("as of")
    print("=== ratings mix (each firm's latest rating per top-200 company, last 365 days) ===")
    print(_fmt(mixes).to_string(), "\n")

    lk = luck(luck_pool(uni, px), px)
    a = lk.attrs
    print(
        f"=== luck baseline: random picks from the top 200 of {a['from']}, held to {a['to']} "
        f"(SPY {a['SPY']:+.1%}, equal-weight top 200 {a['EW pool']:+.1%}) ==="
    )
    print(_fmt(lk).to_string())
    lv = luck(luck_pool(uni, px, volatile=True), px)
    print(
        f"--- added after: random picks from the 40 most volatile of them "
        f"(equal-weight {lv.attrs['EW pool']:+.1%}) ---"
    )
    print(_fmt(lv).to_string())
    mo = momentum_ytd(uni, px)
    spy = px["adj"]["SPY"].loc[LUCK_START:]
    print(
        f"--- added after: plain 12-1 momentum top 10, monthly, same dates: "
        f"{mo.iloc[-1] - 1:+.1%} (max DD {(mo / mo.cummax() - 1).min():+.1%}); SPY "
        f"{spy.iloc[-1] / spy.iloc[0] - 1:+.1%} (max DD {(spy / spy.cummax() - 1).min():+.1%})"
    )

    if args.save:
        OUT.mkdir(parents=True, exist_ok=True)
        tables = {
            "rating_changes": s,
            "tests": pd.DataFrame(tests).set_index("test"),
            "by_year": yr,
            "upside_quintiles": qt,
            "upside_monthly": q["monthly"],
            "target_hits": hr,
            "target_chase": ch,
            "ratings_mix": mixes,
            "luck": lk,
            "luck_volatile40": lv,
        }
        for name, df in tables.items():
            (OUT / f"{name}.csv").write_bytes(df.to_csv(lineterminator="\n").encode())
        print("\nsaved", ", ".join(tables), "->", OUT)


if __name__ == "__main__":
    main()
