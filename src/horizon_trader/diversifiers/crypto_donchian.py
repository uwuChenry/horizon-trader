"""Zarattini, Pagani & Barbon (2025) Donchian 'Combo' on BTC: replication + implementable version.

    uv run python -m horizon_trader.diversifiers.crypto_donchian

Pre-registered: research/diversifiers/crypto_trend/protocol.md, addendum B.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import crypto_trend as C
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S

LOOKBACKS = (5, 10, 20, 30, 60, 90, 150, 250, 360)
PAPER_END = "2025-03-19"


def donchian_position(close: pd.Series, n: int) -> pd.Series:
    """Paper's binary signal: enter on a new n-day closing high, exit on a close at or below a
    trailing stop that ratchets up to the channel midpoint. Row t uses closes up to t only."""
    c = close.to_numpy()
    up = close.rolling(n).max().to_numpy()
    mid = (0.5 * (close.rolling(n).max() + close.rolling(n).min())).to_numpy()
    pos = np.zeros(len(c))
    stop, p = np.nan, 0.0
    for t in range(len(c)):
        if np.isnan(up[t]):
            continue
        if p == 1.0 and c[t] <= stop:
            p = 0.0
        elif p == 0.0 and c[t] >= up[t]:
            p, stop = 1.0, mid[t]
        pos[t] = p
        if p == 1.0:
            stop = max(stop, mid[t])  # the stop used on day t+1
    return pd.Series(pos, index=close.index).where(close.rolling(n).count() == n)


def combo_weight(close: pd.Series, cap: float) -> pd.Series:
    vol = close.pct_change().rolling(90).std() * math.sqrt(C.CRYPTO_YEAR)
    size = (0.25 / vol).clip(upper=cap)
    ws = [donchian_position(close, n) * size for n in LOOKBACKS]
    return (sum(ws) / len(ws)).where(close.rolling(max(LOOKBACKS)).count() == max(LOOKBACKS))


def main() -> None:
    st = S.load()
    rf = st["rf"]
    btc = load_bars(["BTC-USD"])["close"]["BTC-USD"].dropna()
    # B1: paper timing, 2x cap, no costs (w_{t-1} x ret_t), on the crypto calendar
    w2 = combo_weight(btc, 2.0)
    b1_cal = (w2.shift(1) * btc.pct_change()).dropna()
    b1_cal = b1_cal[b1_cal.index >= w2.first_valid_index()]
    # B2: implementable (signal traded at the close of the next candle, 1x cap, band, costs)
    w1 = combo_weight(btc, 1.0)
    b2_cal = C.run(btc, w1, C.COST)
    b2_etf = C.run(btc, w1, 0.0002)
    rows = []
    for name, cal in (
        ("B1 replication (paper timing, 2x, gross)", b1_cal),
        ("B2 implementable (next close, 1x, 0.25%)", b2_cal),
        ("B2 at ETF cost (2 bps)", b2_etf),
    ):
        r = C.to_sessions(cal, st.index)
        ins, oos = r.loc[:PAPER_END], r.loc[PAPER_END:].iloc[1:]
        # the paper's Sharpe is on calendar-day returns without a risk-free rate
        pc = cal.loc["2015-01-01":PAPER_END]
        paper_sharpe = pc.mean() / pc.std() * math.sqrt(C.CRYPTO_YEAR)
        paper_cagr = (1 + pc).prod() ** (C.CRYPTO_YEAR / len(pc)) - 1
        row = {
            "variant": name,
            "paper-style Sharpe 2015-25": paper_sharpe,
            "paper-style CAGR 2015-25": paper_cagr,
            **E.stats(r, rf),
            "Sharpe to 2025-03": E.stats(ins, rf)["Sharpe"],
            "Sharpe 2025-03+ (OOS)": E.stats(oos, rf)["Sharpe"],
            "CAGR 2025-03+": E.stats(oos, rf)["CAGR"],
            "Sharpe 2024-26": E.stats(r.loc["2024":], rf)["Sharpe"],
            "avg weight": (w2 if name.startswith("B1") else w1).loc["2015":].mean(),
        }
        if name.startswith("B2 implementable"):
            v = E.evaluate(r, st, "B2 Donchian")
            print(E.report(v, name), "\n")
            ch = v.checks
            row |= {
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "verdict": v.status,
            }
            ma = C.to_sessions(C.run(btc, C.target_weights(btc), C.COST), st.index)
            print(f"daily corr with the MA-ensemble V1: {r.corr(ma.reindex(r.index)):.2f}")
        rows.append(row)
    t = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(t.round(3).to_string())
    t.to_csv(S.cache_dir() / "crypto_donchian.csv")


if __name__ == "__main__":
    main()
