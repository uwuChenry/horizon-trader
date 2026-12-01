import numpy as np
import pandas as pd

from horizon_trader.macro.fear_timing import (
    band_signal,
    episode_starts,
    hold_signal,
    strategy_returns,
    wilson,
)


def _series(n=300, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    return pd.Series(20 + rng.standard_normal(n).cumsum(), index=idx)


def test_signals_are_causal():
    """Cutting off the future doesn't change row t."""
    x = _series()
    full = {
        "hold": hold_signal(x > 22, 20),
        "band": band_signal(x > 22, x < 18),
        "episodes": episode_starts(x > 22, gap=10),
    }
    for t in (50, 150, 299):
        cut = x.iloc[: t + 1]
        part = {
            "hold": hold_signal(cut > 22, 20),
            "band": band_signal(cut > 22, cut < 18),
            "episodes": episode_starts(cut > 22, gap=10),
        }
        for k in full:
            pd.testing.assert_series_equal(part[k], full[k].iloc[: t + 1], check_names=False)


def test_band_and_episode_logic():
    idx = pd.bdate_range("2021-01-01", periods=8)
    v = pd.Series([10, 31, 25, 19, 22, 35, 33, 15], index=idx, dtype=float)
    assert band_signal(v > 30, v < 20).tolist() == [0, 1, 1, 0, 0, 1, 1, 0]
    assert episode_starts(v > 30, gap=3).tolist() == [0, 1, 0, 0, 0, 1, 0, 0]
    assert episode_starts(v > 30, gap=4).tolist() == [0, 1, 0, 0, 0, 0, 0, 0]
    assert hold_signal(v > 30, 2).tolist() == [0, 1, 1, 0, 0, 1, 1, 1]


def test_signal_trades_at_next_open():
    idx = pd.bdate_range("2021-01-01", periods=6)
    df = pd.DataFrame({"open": [100, 101, 102, 110, 111, 112.0], "irx": 0.0}, index=idx)
    sig = pd.Series([0, 0, 1, 0, 0, 0.0], index=idx)  # decided at the close of day 2
    r = strategy_returns(sig, df, cost=0.0)
    # held from the open of day 3 to the open of day 4 only
    assert r["held"].tolist() == [0, 0, 0, 1, 0]
    assert abs(r["ret"].iloc[3] - (111 / 110 - 1)) < 1e-12
    assert r["ret"].drop(r.index[3]).abs().max() == 0


def test_wilson_interval():
    lo, hi = wilson(9, 10)
    assert 0.55 < lo < 0.6 and 0.98 < hi < 0.99
