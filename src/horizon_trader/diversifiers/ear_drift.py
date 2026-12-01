"""Post-earnings drift by announcement return (EAR), point-in-time top 200, dollar-neutral.

    uv run python -m horizon_trader.diversifiers.ear_drift

Pre-registered rules: research/diversifiers/ear_drift/protocol.md. EAR = 2-session return over
the 8-K session E and E+1 minus SPY; top/bottom 20% vs the trailing 365 days' EARs; held over
sessions E+3..E+22 (entered at the close of E+2).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.earnings_premium import event_dates, to_session
from horizon_trader.diversifiers.tug_of_war import universe_mask
from horizon_trader.execution import costs

HOLD = 20
Q = 0.20
MIN_HISTORY = 200
SLIP_STOCK, SLIP_SPY, BORROW = 0.0002, 0.0001, 0.01


def classify(events: pd.DataFrame) -> pd.DataFrame:
    """events: columns ticker, pos (session index of E), date (session date of E+1), ear.
    Adds side +1/-1/0 using only EARs known before each event's classification date."""
    ev = events.sort_values("date").reset_index(drop=True)
    side = np.zeros(len(ev))
    dates, ears = ev["date"].to_numpy(), ev["ear"].to_numpy()
    for i in range(len(ev)):
        lo = np.searchsorted(dates, dates[i] - np.timedelta64(365, "D"))
        hi = np.searchsorted(dates, dates[i])  # strictly earlier classification dates
        past = ears[lo:hi]
        if len(past) < MIN_HISTORY:
            continue
        if ears[i] >= np.quantile(past, 1 - Q):
            side[i] = 1
        elif ears[i] <= np.quantile(past, Q):
            side[i] = -1
    return ev.assign(side=side)


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    data = M.pit_data()
    c = data["adj"]
    cols = [t for t in data["stock_cols"] if t in c.columns]
    sessions = c.index
    rets = c[cols].pct_change(fill_method=None)
    spy = c["SPY"].pct_change()
    mask = universe_mask(sessions, cols, data["caps"])
    cik_of = data["caps"].sort_values("date").groupby("ticker")["cik"].last().dropna()
    cik_of = cik_of[cik_of.astype(str).str.strip().str.isdigit()]
    rows = []
    for t in cik_of.index:
        if t not in mask.columns or not mask[t].any():
            continue
        pos = to_session(event_dates(cik_of[t]), sessions)
        for p in pos:
            if p < 1 or p + 2 + HOLD >= len(sessions) or not mask[t].iat[p]:
                continue
            r2 = (1 + rets[t].iloc[p : p + 2]).prod() - 1
            m2 = (1 + spy.iloc[p : p + 2]).prod() - 1
            if np.isnan(r2):
                continue
            rows.append({"ticker": t, "pos": p, "date": sessions[p + 1], "ear": r2 - m2})
    ev = classify(pd.DataFrame(rows))
    print(f"{len(ev)} events, {int((ev.side == 1).sum())} long, {int((ev.side == -1).sum())} short")

    longs = pd.DataFrame(False, index=sessions, columns=cols)
    shorts = longs.copy()
    fwd = []
    for e in ev[ev.side != 0].itertuples():
        a, b = e.pos + 3, e.pos + 2 + HOLD  # return sessions E+3 .. E+22
        (longs if e.side > 0 else shorts).iloc[a : b + 1, cols.index(e.ticker)] = True
        r = (1 + rets[e.ticker].iloc[a : b + 1].fillna(0)).prod() - 1
        m = (1 + spy.iloc[a : b + 1].fillna(0)).prod() - 1
        fwd.append({"side": e.side, "adj": r - m})
    fwd = pd.DataFrame(fwd)
    for s_, g in fwd.groupby("side"):
        print(
            f"side {int(s_):+d}: n {len(g)}, mean 20-session SPY-adjusted "
            f"{g['adj'].mean():+.2%} (t {g['adj'].mean() / g['adj'].std() * len(g) ** 0.5:.2f})"
        )

    def book(slip_s: float, slip_m: float, net: bool = True) -> pd.Series:
        nl, ns = longs.sum(axis=1), shorts.sum(axis=1)
        wl = longs.div(nl.replace(0, np.nan), axis=0).fillna(0.0)
        ws = shorts.div(ns.replace(0, np.nan), axis=0).fillna(0.0)
        r = rets.fillna(0.0)
        lr = (wl * r).sum(axis=1).where(nl > 0, spy)
        sr = (ws * r).sum(axis=1).where(ns > 0, spy)
        both_empty = (nl == 0) & (ns == 0)
        gross = (lr - sr).where(~both_empty, 0.0)
        if not net:
            return gross
        w = wl - ws
        spy_w = (nl == 0).astype(float) - (ns == 0).astype(float)
        spy_w[both_empty] = 0.0
        dw = w.diff().abs().sum(axis=1).shift(-1).fillna(0)
        dspy = spy_w.diff().abs().shift(-1).fillna(0)
        cost = dw * (slip_s + 0.5 * costs.SEC_FEE) + dspy * (slip_m + 0.5 * costs.SEC_FEE)
        return gross - cost - (~both_empty).astype(float) * BORROW / 252

    first = ev.loc[ev.side != 0, "date"].min()
    r = book(SLIP_STOCK, SLIP_SPY).loc[first:]
    r0, r5 = book(0, 0).loc[first:], book(0.0005, 0.0005).loc[first:]
    g = book(0, 0, net=False).loc[first:]
    v = E.evaluate(r, streams, "EAR drift")
    print(E.report(v, "EAR drift"), "\n")
    print(
        f"gross Sharpe {E.stats(g, rf)['Sharpe']:.2f}, @0bp {E.stats(r0, rf)['Sharpe']:.2f}, "
        f"@5bp {E.stats(r5, rf)['Sharpe']:.2f}; names held: long "
        f"{longs.loc[first:].sum(axis=1).mean():.1f}, "
        f"short {shorts.loc[first:].sum(axis=1).mean():.1f}"
    )
    print(((1 + r).groupby(r.index.year).prod() - 1).map("{:.1%}".format).to_string())
    pd.DataFrame([{**v.checks, "verdict": v.status}]).to_csv(S.cache_dir() / "ear_drift.csv")


if __name__ == "__main__":
    main()
