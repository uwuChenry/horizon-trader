"""Crypto trend (BTC, ETH) as a diversifier for the book.

    uv run python -m horizon_trader.diversifiers.crypto_trend

Pre-registered rules: research/diversifiers/crypto_trend/protocol.md. Trend score = share of
N in {20, 50, 100, 200} with close > SMA(N); weight = score x min(1, 25% / 90-day vol); the
signal on candle t trades at the close of candle t+1; 10-point rebalance band; 0.25% per side.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S

LOOKBACKS = (20, 50, 100, 200)
VOL_TARGET = 0.25
VOL_WINDOW = 90
BAND = 0.10
COST = 0.0025
CRYPTO_YEAR = 365


def trend_score(close: pd.Series, lookbacks=LOOKBACKS) -> pd.Series:
    """Share of lookbacks with close above its SMA; NaN until the longest SMA exists."""
    votes = [(close > close.rolling(n).mean()).astype(float) for n in lookbacks]
    score = sum(votes) / len(lookbacks)
    return score.where(close.rolling(max(lookbacks)).count() == max(lookbacks))


def vol_scale(close: pd.Series, target: float = VOL_TARGET, window: int = VOL_WINDOW) -> pd.Series:
    vol = close.pct_change().rolling(window).std() * math.sqrt(CRYPTO_YEAR)
    return (target / vol).clip(upper=1.0)


def target_weights(close: pd.Series, trend: bool = True, vol: bool = True) -> pd.Series:
    w = pd.Series(1.0, index=close.index)
    if trend:
        w = w * trend_score(close)
    if vol:
        w = w * vol_scale(close)
    return w


def run(
    close: pd.Series,
    target: pd.Series,
    cost: float = COST,
    band: float = BAND,
    holdings: bool = False,
) -> pd.Series | tuple[pd.Series, pd.Series]:
    """Daily net returns on the coin's own calendar. target[t] (known at close t) is traded at
    the close of t+1, inside a rebalance band; the weight drifts with the price between trades."""
    r = close.pct_change().fillna(0.0).to_numpy()
    tgt = target.shift(1).to_numpy()  # what we may trade at the close of each day
    h, out, held = 0.0, np.zeros(len(r)), np.zeros(len(r))
    started = False
    for i in range(len(r)):
        held[i] = h  # weight held over day i's return
        gross = h * r[i]
        h = h * (1 + r[i]) / (1 + gross) if (1 + gross) != 0 else 0.0  # drift
        t = tgt[i]
        traded = 0.0
        if not np.isnan(t):
            started = True
            if abs(t - h) > band or (t == 0.0 and h != 0.0) or (t >= 0.999 and h < t - 1e-9):
                traded, h = abs(t - h), t
        out[i] = gross - cost * traded
    res = pd.Series(out, index=close.index)
    hold = pd.Series(held, index=close.index)
    first = target.first_valid_index()
    keep = res.index > first if started and first is not None else np.zeros(len(res), bool)
    return (res[keep], hold[keep]) if holdings else res[keep]


def to_sessions(r: pd.Series, sessions: pd.DatetimeIndex) -> pd.Series:
    """Compound calendar-day returns into the NYSE session on or after each date."""
    sessions = sessions.sort_values()
    pos = sessions.searchsorted(r.index, side="left")
    keep = pos < len(sessions)
    lab = sessions[pos[keep]]
    g = np.log1p(r[keep].to_numpy())
    return pd.Series(np.expm1(pd.Series(g, index=lab).groupby(level=0).sum()))


def held_sessions(hold: pd.Series, sessions: pd.DatetimeIndex) -> pd.Series:
    """Mean crypto weight over the calendar days compounded into each NYSE session."""
    pos = sessions.searchsorted(hold.index, side="left")
    keep = pos < len(sessions)
    return pd.Series(hold.to_numpy()[keep], index=sessions[pos[keep]]).groupby(level=0).mean()


def yearly(r: pd.Series) -> pd.Series:
    return (1 + r).groupby(r.index.year).prod() - 1


def main() -> None:
    streams = S.load()
    sessions = streams.index
    px = load_bars(["BTC-USD", "ETH-USD"])["close"]
    btc, eth = px["BTC-USD"].dropna(), px["ETH-USD"].dropna()

    def sleeve(c: pd.Series, cost: float, trend: bool = True, vol: bool = True) -> pd.Series:
        return run(c, target_weights(c, trend, vol), cost)

    def v2(cost: float) -> pd.Series:
        a, b = sleeve(btc, cost), sleeve(eth, cost)
        both = pd.concat([a, b], axis=1).dropna()
        return 0.5 * both.iloc[:, 0] + 0.5 * both.iloc[:, 1]

    variants = {
        "V1 BTC trend": lambda c: sleeve(btc, c),
        "V2 BTC+ETH trend": v2,
        "C1 BTC buy-and-hold": lambda c: sleeve(btc, c, trend=False, vol=False),
        "C2 BTC vol-target only": lambda c: sleeve(btc, c, trend=False),
    }
    rows, yrs = [], {}
    for name, f in variants.items():
        r = to_sessions(f(COST), sessions)
        v = E.evaluate(r, streams, name)
        print(E.report(v, name), "\n")
        spy = streams["SPY"].reindex(r.index)
        worst = spy <= spy.quantile(0.05)
        sens = {
            f"Sharpe @{c:.2%}": E.stats(to_sessions(f(c), sessions), streams["rf"])["Sharpe"]
            for c in (0.001, 0.005)
        }
        ch = v.checks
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
                "corr SPY worst 5%": r[worst].corr(spy[worst]),
                "mean on SPY worst 5%": r[worst].mean(),
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack corr": ch.get("stack_corr"),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                **sens,
                "verdict": v.status if name.startswith("V") else "control",
            }
        )
        yrs[name] = yearly(r)
    table = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 260, "display.max_columns", 40):
        print(table.round(3).to_string())
        yt = pd.DataFrame(yrs)
        yt["SPY"] = yearly(streams["SPY"].dropna())
        yt["book"] = yearly(streams["book"].dropna())
        print(yt.loc[2014:].map(lambda x: f"{x:.0%}" if pd.notna(x) else "").to_string())
    table.to_csv(S.cache_dir() / "crypto_trend.csv")
    yt.to_csv(S.cache_dir() / "crypto_trend_yearly.csv")


if __name__ == "__main__":
    main()
