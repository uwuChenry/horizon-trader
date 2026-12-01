"""Overnight-only holding (close auction -> next open auction) of GLD, TLT and IEF.

    uv run python -m horizon_trader.diversifiers.overnight_assets

Pre-registered rules: research/diversifiers/overnight_assets/protocol.md.
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs

TICKERS = ("GLD", "TLT", "IEF")


def split(opens: pd.Series, closes: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(overnight, intraday) simple returns on each session."""
    return (opens / closes.shift(1) - 1).dropna(), (closes / opens - 1).dropna()


def overnight_sleeve(opens: pd.Series, closes: pd.Series, slip: float) -> pd.Series:
    """Buy at the close, sell at the next open, every session: 2 fills a day."""
    on, _ = split(opens, closes)
    return on - 2 * slip - costs.SEC_FEE


def main() -> None:
    st = S.load()
    rf = st["rf"]
    bars = load_bars(list(TICKERS))
    rows = []
    for t in TICKERS:
        o, c = bars["open"][t].dropna(), bars["close"][t].dropna()
        idx = o.index.intersection(c.index)
        o, c = o.loc[idx], c.loc[idx]
        on, intra = split(o, c)
        bh = c.pct_change().dropna()
        r = overnight_sleeve(o, c, 0.0001)
        r0, r2 = overnight_sleeve(o, c, 0.0), overnight_sleeve(o, c, 0.0002)
        h1, h2 = E.halves(r.index)
        row = {
            "etf": t,
            "from": r.index[0].date(),
            "overnight %/yr": on.mean() * 252,
            "intraday %/yr": intra.mean() * 252,
            "overnight h1/h2": f"{on.loc[h1].mean() * 252:.1%}/{on.loc[h2].mean() * 252:.1%}",
            "intraday h1/h2": f"{intra.loc[h1].mean() * 252:.1%}/{intra.loc[h2].mean() * 252:.1%}",
            "B&H Sharpe h1/h2": f"{E.stats(bh.loc[h1], rf)['Sharpe']:.2f}/"
            f"{E.stats(bh.loc[h2], rf)['Sharpe']:.2f}",
            **{f"sleeve {k}": v for k, v in E.stats(r, rf).items() if k != "n"},
            "sleeve h1/h2": f"{E.stats(r.loc[h1], rf)['Sharpe']:.2f}/"
            f"{E.stats(r.loc[h2], rf)['Sharpe']:.2f}",
            "Sharpe @0bp": E.stats(r0, rf)["Sharpe"],
            "Sharpe @2bp": E.stats(r2, rf)["Sharpe"],
            "beats B&H both halves": E.stats(r.loc[h1], rf)["Sharpe"]
            > E.stats(bh.loc[h1], rf)["Sharpe"]
            and E.stats(r.loc[h2], rf)["Sharpe"] > E.stats(bh.loc[h2], rf)["Sharpe"],
        }
        if t == "GLD":
            v = E.evaluate(r, st, "GLD overnight")
            print(E.report(v, "O1 GLD overnight (primary)"), "\n")
            row["verdict"] = v.status
        rows.append(row)
    tab = pd.DataFrame(rows).set_index("etf")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(tab.round(3).T.to_string())
    tab.to_csv(S.cache_dir() / "overnight_assets.csv")


if __name__ == "__main__":
    main()
