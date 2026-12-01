"""Month-end dollar flows from equity hedge rebalancing (Melvin & Prins 2015), traded with UUP.

    uv run python -m horizon_trader.diversifiers.fx_month_end

Pre-registered rules: research/diversifiers/fx_month_end/protocol.md. At the close of T-2 (T =
month's last session): rel = SPY MTD - EFA MTD; hold UUP x -sign(rel) over sessions T-1, T.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.rebalancing import sessions_left
from horizon_trader.execution import costs

SLIP, BORROW = 0.0003, 0.01


def positions(closes: pd.DataFrame, offset: int = 0) -> pd.Series:
    """Position held over each session's return: -sign(SPY MTD - EFA MTD at the close of T-2)
    on the month's last 2 sessions (shifted `offset` sessions earlier for a placebo)."""
    idx = closes.index
    left = pd.Series(sessions_left(idx), index=idx)
    month = idx.to_period("M")
    ends = closes.groupby(month).tail(1)  # last close of each month
    base = ends.reindex(idx).shift(1).ffill()  # previous month-end close, known since then
    mtd = closes / base - 1
    rel = mtd["SPY"] - mtd["EFA"]
    pos = pd.Series(0.0, index=idx)
    sig_day = left == (2 + offset)  # close of T-2 (or the placebo's equivalent)
    hold = (left == offset) | (left == 1 + offset)
    s = (-np.sign(rel)).where(sig_day).ffill()
    pos[hold] = s[hold]
    return pos


def run(uup: pd.Series, pos: pd.Series, slip: float = SLIP) -> pd.Series:
    r = pos * uup.pct_change()
    trades = pos.diff().abs().fillna(pos.abs())
    c = trades.shift(-1).fillna(0) * (slip + 0.5 * costs.SEC_FEE)
    fin = pos.clip(upper=0).abs() * BORROW / 252
    return (r - c - fin).dropna()


def main() -> None:
    st = S.load()
    px = load_bars(["UUP", "SPY", "EFA"])["close"][["UUP", "SPY", "EFA"]].dropna()
    pos = positions(px[["SPY", "EFA"]])
    r = run(px["UUP"], pos)
    longx = pos.clip(lower=0).reindex(r.index).fillna(0)
    v = E.evaluate(r, st, "FX month-end", exposure=longx)
    print(E.report(v, "UUP month-end hedge-rebalancing flow"), "\n")
    ret = px["UUP"].pct_change()
    for label, off in (("window", 0), ("placebo T-11..T-10", 10)):
        p = positions(px[["SPY", "EFA"]], off)
        win = (p * ret)[p != 0]
        per = win.groupby(win.index.to_period("M")).sum()
        for a, b in (("2008", "2014"), ("2015", "2026")):
            x = per.loc[a:b]
            print(
                f"{label} {a}-{b}: {len(x)} months, mean signed return {x.mean() * 1e4:+.1f} bps "
                f"(t {x.mean() / x.std() * len(x) ** 0.5:.2f}), hit {(x > 0).mean():.0%}"
            )
    pd.DataFrame([{**v.checks, "verdict": v.status}]).to_csv(S.cache_dir() / "fx_month_end.csv")


if __name__ == "__main__":
    main()
