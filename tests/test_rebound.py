import numpy as np
import pandas as pd

from horizon_trader.macro.rebound import capture, returns, state_table, weights


def _close(n=900, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2018-01-01", periods=n)
    return pd.Series(100 * np.exp(rng.normal(0.0003, 0.012, n).cumsum()), index=idx)


def test_weights_are_causal():
    """Cutting off the future doesn't change row t (including mid-month cuts)."""
    close = _close()
    full = weights(close)
    for t in (300, 457, 700, 899):
        part = weights(close.iloc[: t + 1])
        for k in full:
            pd.testing.assert_series_equal(part[k], full[k].iloc[: t + 1], check_names=False)


def test_weights_stay_long_only_and_unlevered():
    for k, w in weights(_close()).items():
        v = w.dropna()
        assert v.between(0, 1).all(), k


def test_returns_trade_at_the_next_close():
    idx = pd.bdate_range("2021-01-01", periods=6)
    df = pd.DataFrame({"close": [100, 100, 100, 110, 121, 121.0], "irx": 0.0}, index=idx)
    w = pd.Series([0, 1, 0, 0, 0, 0.0], index=idx)  # decided at the close of day 1
    r = returns(w, df, cost=0.0)
    # first two rows are warm-up; traded at the close of day 2, it earns day 3's +10% only
    assert list(r.index) == list(idx[2:])
    assert r["held"].tolist() == [0, 1, 0, 0]
    assert abs(r.loc[idx[3], "ret"] - 0.10) < 1e-12
    assert r["ret"].drop(idx[3]).abs().max() == 0


def test_buy_and_hold_capture_is_zero_avoided_full_rebound():
    idx = pd.bdate_range("2021-01-01", periods=10)
    px = [100, 100, 100, 90, 70, 60, 80, 100, 101, 102.0]  # two warm-up rows first
    df = pd.DataFrame({"close": px, "irx": 0.0}, index=idx)
    r = returns(pd.Series(1.0, index=idx), df, cost=0.0)
    c = capture(r, df["close"], -0.20)
    assert len(c) == 1
    assert abs(c["fall_avoided"].iloc[0]) < 1e-9
    assert abs(c["rebound_captured"].iloc[0] - 1) < 1e-9


def test_state_table_has_four_states():
    t = state_table(_close(2500, seed=9))
    assert list(t.index) == ["bull", "correction", "bear", "rebound"]
    assert abs(t["months%"].sum() - 100) < 1e-9
