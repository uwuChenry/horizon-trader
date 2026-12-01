"""Dollar-neutral 12-1 momentum across sector and country ETFs (long top third, short bottom).

    uv run python -m horizon_trader.diversifiers.xs_etf_momentum

Pre-registered rules: research/diversifiers/xs_etf_momentum/protocol.md.
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends, run_weights

SECT = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
CTRY = ["EWA", "EWC", "EWD", "EWG", "EWH", "EWI", "EWJ", "EWL", "EWM", "EWN", "EWP", "EWQ",
        "EWS", "EWU", "EWW", "EWY", "EWT", "EWZ", "EWK", "EWO"]  # fmt: skip
UNIVERSES = {"SECT": (SECT, 0.0005), "CTRY": (CTRY, 0.001)}
BORROW = 0.01


def momentum_targets(closes: pd.DataFrame) -> pd.DataFrame:
    """Month-end weights: +1/k for the top third by 12-1 return, -1/k for the bottom third.
    Row t uses closes up to t only."""
    mom = closes.shift(21) / closes.shift(252) - 1
    rows = {}
    for d in month_ends(closes.index):
        m = mom.loc[d].dropna()
        if len(m) < 6:
            continue
        k = len(m) // 3
        w = pd.Series(0.0, index=closes.columns)
        w[m.nlargest(k).index] = 1.0 / k
        w[m.nsmallest(k).index] = -1.0 / k
        rows[d] = w
    return pd.DataFrame(rows).T


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    rows, yrs = [], {}
    for name, (uni, slip) in UNIVERSES.items():
        bars = load_bars(uni)
        c, o = bars["close"][uni], bars["open"][uni]
        tw = momentum_targets(c)
        r, turn = run_weights(tw, o, c, slip, BORROW)
        r2, _ = run_weights(tw, o, c, 2 * slip, BORROW)
        v = E.evaluate(r, streams, name)
        print(E.report(v, name), "\n")
        ch = v.checks
        y = (1 + r).groupby(r.index.year).prod() - 1
        yrs[name] = y
        rows.append(
            {
                "variant": name,
                "from": r.index[0].date(),
                **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "Sharpe h1": ch["sharpe_h1"],
                "Sharpe h2": ch["sharpe_h2"],
                "Sharpe @2x slip": E.stats(r2, rf)["Sharpe"],
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "corr winners": v.corr.get("winners"),
                "corr SPY": v.corr.get("SPY"),
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "turnover/yr": turn.sum() / (len(r) / 252),
                "2009": y.get(2009),
                "2022": y.get(2022),
                "verdict": v.status,
            }
        )
    table = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(table.round(3).to_string())
        print(pd.DataFrame(yrs).map(lambda x: f"{x:.1%}").to_string())
    table.to_csv(S.cache_dir() / "xs_etf_momentum.csv")
    pd.DataFrame(yrs).to_csv(S.cache_dir() / "xs_etf_momentum_yearly.csv")


if __name__ == "__main__":
    main()
