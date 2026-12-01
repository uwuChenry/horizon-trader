"""Short VIX futures carry (SVXY) only in contango (VIX < VIX3M), as a diversifier check.

    uv run python -m horizon_trader.diversifiers.vix_carry

Pre-registered rules: research/diversifiers/vix_carry/protocol.md.
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs

SLIP = 0.0005


def contango_position(vix: pd.Series, vix3m: pd.Series) -> pd.Series:
    """1 when VIX < VIX3M at the close of t; row t uses data up to t only."""
    df = pd.concat([vix, vix3m], axis=1, keys=["v", "v3"]).dropna()
    return (df["v"] < df["v3"]).astype(float)


def run(svxy: pd.Series, pos: pd.Series, slip: float = SLIP) -> pd.Series:
    """Signal at close t, traded at the close of t+1, earning from t+2."""
    held = pos.reindex(svxy.index).ffill().shift(2).fillna(0.0)
    traded = held.diff().abs().fillna(held)
    return (held * svxy.pct_change() - traded * (slip + 0.5 * costs.SEC_FEE)).dropna()


def main() -> None:
    st = S.load()
    rf = st["rf"]
    px = load_bars(["SVXY", "^VIX", "^VIX3M"])["close"]
    pos = contango_position(px["^VIX"], px["^VIX3M"])
    svxy = px["SVXY"].dropna()
    r = run(svxy, pos)
    r = r[r.index >= svxy.index[0] + pd.Timedelta(days=5)]
    v = E.evaluate(r, st, "SVXY contango")
    print(E.report(v, "SVXY short-vol carry, contango only"), "\n")
    bh = svxy.pct_change().dropna()
    spy = st["SPY"].reindex(r.index)
    worst = spy <= spy.quantile(0.05)
    yr = (1 + r).groupby(r.index.year).prod() - 1
    print(
        f"share of days invested {pos.reindex(r.index).ffill().shift(2).mean():.0%}; "
        f"SVXY buy-and-hold Sharpe {E.stats(bh, rf)['Sharpe']:.2f}, max DD "
        f"{E.stats(bh, rf)['max_DD']:.0%}; corr with SPY on its worst 5% days "
        f"{r[worst].corr(spy[worst]):.2f}, mean {r[worst].mean():.2%}"
    )
    print(
        "2018-02-05:",
        f"{r.get(pd.Timestamp('2018-02-05'), float('nan')):.1%}",
        "| 2018-02-06:",
        f"{r.get(pd.Timestamp('2018-02-06'), float('nan')):.1%}",
        "| Mar 2020:",
        f"{((1 + r.loc['2020-03']).prod() - 1):.1%}",
    )
    print(yr.map("{:.1%}".format).to_string())
    pd.DataFrame([{**v.checks, "verdict": v.status}]).to_csv(S.cache_dir() / "vix_carry.csv")


if __name__ == "__main__":
    main()
