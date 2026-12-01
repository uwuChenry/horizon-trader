"""Cash-aware excess returns: the repo-wide re-score convention (research/scoring_audit/).

The simulators (PaperBroker, diversifiers.sim) pay no interest on idle cash and charge none on
borrowing. Two habits followed from that:
- **Sharpe at a 0% rate** (backtest.metrics, analytics, most intraday studies) flatters fully
  invested strategies and their buy-and-hold benchmarks.
- **Subtracting the T-bill rate from the whole account** (book_variants_15k, book_upgrade_15k,
  the diversifier `book` stream) charges interest on cash that earned nothing, so it penalizes
  books that hold cash.

The convention here credits idle cash at the T-bill rate and charges margin at T-bill + 1.5% on
borrowing, with x the long exposure held from the previous close:

    credited = r + (1 - x) * rf - max(x - 1, 0) * spread / 252
    excess   = credited - rf  =  r - x * rf - max(x - 1, 0) * spread / 252

An intraday-only strategy (x = 0 overnight) keeps its raw return as its excess return. Buy and
hold (x = 1) gets r - rf.
"""

from __future__ import annotations

import math

import pandas as pd

MARGIN_SPREAD = 0.015  # IBKR Pro, USD balances under $100k: benchmark + 1.5%


def long_exposure(trades: pd.DataFrame, closes: pd.DataFrame, equity: pd.Series) -> pd.Series:
    """Long market value / equity at each close, rebuilt from a BacktestResult's fills."""
    if trades.empty:
        return pd.Series(0.0, index=equity.index)
    qty = trades.pivot_table(index="date", columns="symbol", values="quantity", aggfunc="sum")
    qty = qty.reindex(equity.index).fillna(0.0).cumsum()
    px = closes.reindex(index=equity.index, columns=qty.columns).ffill()
    mv = (qty.clip(lower=0.0) * px).sum(axis=1)
    return (mv / equity).fillna(0.0)


def credited(
    r: pd.Series, exposure: pd.Series, rf: pd.Series, spread: float = MARGIN_SPREAD
) -> pd.Series:
    """Daily returns with idle cash earning T-bills and borrowing paying T-bill + spread.
    `exposure` is the long exposure at each close; day t uses the value from t-1's close."""
    x = exposure.reindex(r.index.union(exposure.index)).ffill().shift(1).reindex(r.index)
    x = x.fillna(0.0)
    f = rf.reindex(r.index).ffill().fillna(0.0)
    return r + (1.0 - x) * f - (x - 1.0).clip(lower=0.0) * spread / 252


def stats(r: pd.Series, rf: pd.Series) -> dict:
    """CAGR, Sharpe of r - rf, vol and max drawdown of a daily return series."""
    r = r.dropna()
    ex = r - rf.reindex(r.index).ffill().fillna(0.0)
    eq = (1 + r).cumprod()
    years = len(r) / 252
    sd = ex.std()
    return {
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Sharpe": ex.mean() / sd * math.sqrt(252) if sd > 0 else float("nan"),
        "vol": r.std() * math.sqrt(252),
        "max_DD": (eq / eq.cummax() - 1).min(),
    }


def sharpe_rf0(r: pd.Series) -> float:
    r = r.dropna()
    return r.mean() / r.std() * math.sqrt(252) if r.std() > 0 else float("nan")
