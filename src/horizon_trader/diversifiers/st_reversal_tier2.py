"""Addendum A of research/diversifiers/st_reversal/protocol.md: the same weekly reversal rules on
ranks 301-600 by 21-session dollar volume (point in time).

    uv run python -m horizon_trader.diversifiers.st_reversal_tier2
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends, run_weights
from horizon_trader.diversifiers.st_reversal import (
    BORROW,
    industry_adjust,
    sic_map,
    targets_from,
    week_ends,
)

LO, HI = 300, 600
SLIP = 0.0002


def liquidity_tier(dollar_vol: pd.DataFrame, cols, lo: int = LO, hi: int = HI) -> pd.DataFrame:
    """Boolean date x ticker: ranks lo+1..hi by dollar volume at the latest month-end <= t."""
    dv = dollar_vol[cols]
    mask = pd.DataFrame(False, index=dv.index, columns=cols)
    ends = month_ends(dv.index)
    for i, d in enumerate(ends):
        ranked = dv.loc[d].dropna().sort_values(ascending=False).index[lo:hi]
        nxt = ends[i + 1] if i + 1 < len(ends) else dv.index[-1] + pd.Timedelta(days=1)
        mask.loc[(dv.index > d) & (dv.index <= nxt), ranked] = True
    return mask


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    data = M.pit_data()
    c, o = data["adj"], data["adj_open"]
    cols = [t for t in data["stock_cols"] if t in c.columns]
    c, o = c[cols], o[cols]
    mask = liquidity_tier(data["dollar_vol"], cols)
    tradable = o.shift(-1).notna() & c.notna()
    r5 = (c / c.shift(5) - 1).where(mask & tradable)
    weeks = week_ends(c.index)[:-1]
    sic = sic_map(data["caps"])
    print(f"SIC coverage in tier: {mask.any().loc[lambda x: x].index.isin(sic.index).mean():.0%}")
    rows = []
    for name, sig in {
        "R1 tier2 raw": r5,
        "R2 tier2 within-industry": industry_adjust(r5, mask & tradable, sic),
    }.items():
        tw = targets_from(sig, weeks)
        names = list(tw.columns)
        r, turn = run_weights(tw, o[names], c[names], SLIP, BORROW)
        g, _ = run_weights(tw, o[names], c[names], 0.0, 0.0, 0.0)
        v = E.evaluate(r, streams, name.split()[0])
        print(E.report(v, name), "\n")
        h1, h2 = E.halves(r.index)
        rows.append(
            {
                "strategy": name,
                **E.stats(r, rf),
                "gross bps/week": g.mean() * 252 / 52 * 1e4,
                "gross t": g.mean() / g.std() * np.sqrt(len(g)),
                "Sharpe h1": E.stats(r.loc[h1], rf)["Sharpe"],
                "Sharpe h2": E.stats(r.loc[h2], rf)["Sharpe"],
                "corr book": v.checks["corr_book_daily"],
                "tail beta": v.checks["tail_beta_book"],
            }
        )
    table = pd.DataFrame(rows).set_index("strategy")
    print(table.round(3).to_string())
    table.to_csv(S.cache_dir() / "st_reversal_tier2.csv")


if __name__ == "__main__":
    main()
