import numpy as np
import pandas as pd
import pytest

from horizon_trader.backtest import excess as X


def _idx(n=6):
    return pd.bdate_range("2024-01-01", periods=n)


def test_credited_uses_yesterdays_exposure():
    idx = _idx()
    r = pd.Series(0.001, index=idx)
    rf = pd.Series(0.0002, index=idx)
    x = pd.Series([1.0, 0.0, 1.5, 1.0, 0.25, 0.0], index=idx)
    out = X.credited(r, x, rf)
    s = X.MARGIN_SPREAD / 252
    expected = [0.001 + 0.0002]  # day 0: no exposure known yet -> all cash
    expected += [0.001, 0.001 + 0.0002, 0.001 - 0.5 * 0.0002 - 0.5 * s, 0.001]
    expected += [0.001 + 0.75 * 0.0002]
    np.testing.assert_allclose(out.to_numpy(), expected)


def test_excess_of_credited_is_r_minus_x_rf():
    idx = _idx(300)
    rng = np.random.default_rng(1)
    r = pd.Series(rng.normal(0, 0.01, len(idx)), index=idx)
    rf = pd.Series(0.0001, index=idx)
    x = pd.Series(rng.uniform(0, 1, len(idx)), index=idx)
    ex = X.credited(r, x, rf) - rf
    np.testing.assert_allclose(ex, r - x.shift(1).fillna(0.0) * rf)
    # intraday-only (x = 0): excess = raw return; buy and hold (x = 1): r - rf
    np.testing.assert_allclose(X.credited(r, x * 0, rf) - rf, r)
    np.testing.assert_allclose(
        X.credited(r, x * 0 + 1, rf).iloc[1:] - rf.iloc[1:], (r - rf).iloc[1:]
    )


def test_long_exposure_from_fills():
    idx = _idx(4)
    closes = pd.DataFrame({"A": [10.0, 11.0, 12.0, 12.0], "B": [5.0, 5.0, 5.0, 5.0]}, index=idx)
    trades = pd.DataFrame(
        {
            "date": [idx[0], idx[0], idx[2]],
            "symbol": ["A", "B", "A"],
            "quantity": [10, 20, -5],
            "price": [10.0, 5.0, 12.0],
            "commission": [0.0, 0.0, 0.0],
        }
    )
    equity = pd.Series(400.0, index=idx)
    x = X.long_exposure(trades, closes, equity)
    assert x.iloc[0] == pytest.approx((100 + 100) / 400)
    assert x.iloc[1] == pytest.approx((110 + 100) / 400)
    assert x.iloc[2] == pytest.approx((60 + 100) / 400)
    assert X.long_exposure(trades.iloc[:0], closes, equity).eq(0).all()
