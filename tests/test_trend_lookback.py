import numpy as np
import pandas as pd

from horizon_trader.macro.trend_lookback import drawdowns, ret_signal, sma_signal


def test_signals_are_causal():
    """Cutting off the future doesn't change row t."""
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2020-01-01", periods=400)
    close = pd.Series(100 * np.exp(rng.normal(0.0003, 0.01, 400).cumsum()), index=idx)
    for t in (70, 200, 399):
        cut = close.iloc[: t + 1]
        for f in (ret_signal, sma_signal):
            pd.testing.assert_series_equal(f(cut, 60), f(close, 60).iloc[: t + 1])


def test_ret_signal_compares_with_n_sessions_ago():
    idx = pd.bdate_range("2021-01-01", periods=5)
    close = pd.Series([10, 11, 9, 12, 8.0], index=idx)
    s = ret_signal(close, 2)
    assert s.iloc[:2].isna().all()
    assert s.iloc[2:].tolist() == [0.0, 1.0, 0.0]


def test_drawdowns_finds_episodes():
    idx = pd.bdate_range("2021-01-01", periods=9)
    close = pd.Series([100, 90, 80, 100, 105, 95, 85, 88, 90.0], index=idx)
    eps = drawdowns(close, depth=-0.15)
    assert len(eps) == 2
    first, second = eps.iloc[0], eps.iloc[1]
    assert first["peak"] == idx[0] and first["trough"] == idx[2] and first["recovered"] == idx[3]
    assert abs(first["depth"] + 0.20) < 1e-12
    # the second dip (105 -> 85, -19%) is still open at the end
    assert second["peak"] == idx[4] and pd.isna(second["recovered"])
    assert len(drawdowns(close, depth=-0.195)) == 1


def test_episode_table_handles_an_open_drawdown():
    from horizon_trader.macro.fear_timing import strategy_returns
    from horizon_trader.macro.trend_lookback import episode_table

    idx = pd.bdate_range("2021-01-01", periods=9)
    px = [100, 90, 80, 100, 105, 95, 85, 88, 90.0]
    df = pd.DataFrame({"open": px, "close": px, "irx": 0.0}, index=idx)
    r = strategy_returns(ret_signal(df["close"], 1).fillna(1.0), df, cost=0.0)
    t = episode_table(df, r)
    assert t["recovered"].tolist()[-1] == "ongoing"
