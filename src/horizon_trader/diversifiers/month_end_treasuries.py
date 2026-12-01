"""End-of-month Treasury returns (Hartley & Schwarz): IEF over each month's last 2 sessions.

    uv run python -m horizon_trader.diversifiers.month_end_treasuries

Pre-registered rules: research/diversifiers/month_end_treasuries/protocol.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import fomc_bonds as F
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.rebalancing import sessions_left

OOS = "2019-01-01"


def month_end_mask(sessions: pd.DatetimeIndex, last_n: int = 2, offset: int = 0) -> pd.Series:
    """True on the month's last `last_n` sessions (shifted `offset` sessions earlier)."""
    left = sessions_left(sessions)  # 0 on the month's last session (calendar-completed)
    return pd.Series((left >= offset) & (left < offset + last_n), index=sessions)


def per_month(ret: pd.Series, mask: pd.Series) -> pd.Series:
    m = mask.reindex(ret.index).fillna(False)
    g = np.log1p(ret[m]).groupby(ret[m].index.to_period("M")).sum()
    return np.expm1(g)


def main() -> None:
    st = S.load()
    rf = st["rf"]
    px = load_bars(["IEF", "TLT"])["close"]
    rows = []
    for t, n in (("IEF", 2), ("TLT", 2), ("IEF", 1)):
        c = px[t].dropna().loc["2002-08":]
        mask = month_end_mask(c.index, n)
        r = F.run(c, mask, 0.0002)
        held = mask.reindex(r.index).fillna(False).astype(float)
        ret = c.pct_change().dropna()
        pm = per_month(ret, mask)
        plac = per_month(ret, month_end_mask(c.index, n, offset=10))
        name = f"{t} last {n} session{'s' if n > 1 else ''}"
        row = {"variant": name}
        for a, b in (("2002", "2010"), ("2011", "2018"), ("2019", "2026")):
            x, p = pm.loc[a:b], plac.loc[a:b]
            tval = x.mean() / x.std() * len(x) ** 0.5
            row[f"{a}-{b} bps/month (t)"] = f"{x.mean() * 1e4:+.1f} ({tval:.2f})"
            row[f"{a}-{b} placebo"] = f"{p.mean() * 1e4:+.1f}"
        sa = E.stats(r, rf, exposure=held)
        h1, h2 = E.halves(r.index)
        row |= {
            "Sharpe (fin.-aware)": sa["Sharpe"],
            "t": sa["t"],
            "h1/h2": f"{E.stats(r.loc[h1], rf, exposure=held)['Sharpe']:.2f}/"
            f"{E.stats(r.loc[h2], rf, exposure=held)['Sharpe']:.2f}",
            "2019+ Sharpe": E.stats(r.loc[OOS:], rf, exposure=held)["Sharpe"],
        }
        if name == "IEF last 2 sessions":
            v = E.evaluate(r, st, "IEF month-end", exposure=held)
            print(E.report(v, "M1 IEF last 2 sessions (primary)"), "\n")
            oos_ok = pm.loc[OOS:].mean() > 0
            row |= {
                "corr book": v.checks["corr_book_daily"],
                "tail beta": v.checks["tail_beta_book"],
                "OOS mean > 0": oos_ok,
                "verdict": v.status if oos_ok else "dead",
            }
        rows.append(row)
    tab = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(tab.T.to_string())
    tab.to_csv(S.cache_dir() / "month_end_treasuries.csv")


if __name__ == "__main__":
    main()
