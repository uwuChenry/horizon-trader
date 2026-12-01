"""Trend on non-equity ETFs (currencies, commodities, bonds), long/short, as a diversifier.

    uv run python -m horizon_trader.diversifiers.etf_cta

Pre-registered rules: research/diversifiers/etf_cta/protocol.md. MOP = sign of 12-month excess
return; HOP = mean of 1/3/12-month signs; weight = signal x 40% / EWMA vol (com 60) / N, gross
capped at 2x; monthly, formed at the month-end close, traded at the next open.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends, run_weights

FX = ["FXE", "FXY", "FXB", "FXA", "FXC", "FXF"]
COMMOD = ["GLD", "SLV", "USO", "UNG", "DBA", "DBB"]
BONDS = ["TLT", "IEF", "TIP", "BWX"]
WIDE = {"UNG", "DBA", "DBB", "BWX"}
UNIVERSES = {"FXC": FX + COMMOD, "FXCB": FX + COMMOD + BONDS}
ASSET_VOL = 0.40
MAX_GROSS = 2.0
BORROW = 0.01


def excess_return(closes: pd.DataFrame, rf: pd.Series, days: int) -> pd.DataFrame:
    """Trailing `days` return minus the compounded T-bill over the window (row t: data <= t)."""
    ret = closes / closes.shift(days) - 1
    cash = (1 + rf.reindex(closes.index).fillna(0.0)).cumprod()
    rf_win = cash / cash.shift(days) - 1
    return ret.sub(rf_win, axis=0)


def signals(closes: pd.DataFrame, rf: pd.Series, kind: str) -> pd.DataFrame:
    if kind == "MOP":
        return np.sign(excess_return(closes, rf, 252))
    parts = [np.sign(excess_return(closes, rf, d)) for d in (21, 63, 252)]
    full = parts[-1].notna()
    return (sum(p.fillna(0.0) for p in parts) / 3).where(full)


def ewma_vol(closes: pd.DataFrame) -> pd.DataFrame:
    return closes.pct_change(fill_method=None).ewm(com=60, min_periods=60).std() * math.sqrt(252)


def target_weights(closes: pd.DataFrame, rf: pd.Series, kind: str) -> pd.DataFrame:
    """Month-end targets. Row t uses closes up to t only."""
    sig = signals(closes, rf, kind)
    vol = ewma_vol(closes)
    raw = sig * ASSET_VOL / vol
    n = raw.notna().sum(axis=1).replace(0, np.nan)
    w = raw.div(n, axis=0)
    gross = w.abs().sum(axis=1)
    w = w.mul((MAX_GROSS / gross).clip(upper=1.0), axis=0)
    ends = month_ends(closes.index)
    return w.loc[ends[ends.isin(w.dropna(how="all").index)]]


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    tickers = sorted(set(FX + COMMOD + BONDS))
    bars = load_bars(tickers)
    closes, opens = bars["close"][tickers], bars["open"][tickers]
    rows, curves = [], {}
    for uname, uni in UNIVERSES.items():
        start = closes[uni].apply(lambda s: s.first_valid_index()).max() + pd.Timedelta(days=380)
        for kind in ("MOP", "HOP"):
            name = f"{uname}-{kind}"
            tw = target_weights(closes[uni], rf, kind)
            tw = tw[tw.index >= start]
            slip = pd.Series({t: 0.001 if t in WIDE else 0.0005 for t in uni})
            r, turn = run_weights(tw, opens[uni], closes[uni], slip, BORROW)
            r10, _ = run_weights(tw, opens[uni], closes[uni], 0.001, BORROW)
            curves[name] = r
            v = E.evaluate(r, streams, name)
            print(E.report(v, name), "\n")
            ch = v.checks
            spy = streams["SPY"].reindex(r.index)
            worst = spy <= spy.quantile(0.05)
            yr = (1 + r).groupby(r.index.year).prod() - 1
            rows.append(
                {
                    "variant": name,
                    "from": r.index[0].date(),
                    **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                    "Sharpe h1": ch["sharpe_h1"],
                    "Sharpe h2": ch["sharpe_h2"],
                    "corr book d": ch["corr_book_daily"],
                    "corr book w": ch["corr_book_weekly"],
                    "tail beta": ch["tail_beta_book"],
                    "mean on SPY worst 5%": r[worst].mean(),
                    "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                    "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                    "stack": ch.get("stack_sharpe"),
                    "stack+": ch.get("stack_plus_sharpe"),
                    "Sharpe @10bp": E.stats(r10, rf)["Sharpe"],
                    "turnover/yr": turn.sum() / (len(r) / 252),
                    "2008": yr.get(2008),
                    "2020": yr.get(2020),
                    "2022": yr.get(2022),
                    "verdict": v.status,
                }
            )
            # P&L share by asset class (approximate: target weight x next-month asset return)
    table = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 260, "display.max_columns", 30):
        print(table.round(3).to_string())
        yrs = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in curves.items()})
        print(yrs.map(lambda x: f"{x:.1%}").to_string())
    table.to_csv(S.cache_dir() / "etf_cta.csv")
    yrs.to_csv(S.cache_dir() / "etf_cta_yearly.csv")


if __name__ == "__main__":
    main()
