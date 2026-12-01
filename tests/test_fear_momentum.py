import numpy as np
import pandas as pd

from horizon_trader.macro.fear_momentum import (
    faber_flag,
    ls_returns,
    month_end_signal,
    trend_rebound,
    tsmom_flag,
    updown_state,
)


def _prices(n=700, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2019-01-01", periods=n)
    return pd.Series(100 * np.exp(rng.normal(0.0003, 0.01, n).cumsum()), index=idx)


def _signals(close: pd.Series) -> dict[str, pd.Series]:
    rf = pd.Series(0.0001, index=close.index)
    ret5 = close.pct_change(5)
    above = close > close.rolling(200).mean()
    return {
        "faber": month_end_signal(faber_flag(close)),
        "tsmom": month_end_signal(tsmom_flag(close, rf)),
        "updown": updown_state(ret5 > 0, ret5 < 0, -1.0),
        "rebound": trend_rebound(above, ret5 > 0.02, 0.0),
    }


def test_signals_are_causal():
    """Cutting off the future doesn't change row t (incl. a cut in the middle of a month)."""
    close = _prices()
    full = _signals(close)
    for t in (260, 333, 450, 699):
        part = _signals(close.iloc[: t + 1])
        for k in full:
            pd.testing.assert_series_equal(part[k], full[k].iloc[: t + 1], check_names=False)


def test_month_end_signal_holds_through_next_month():
    idx = pd.bdate_range("2021-01-25", "2021-02-26")
    flag = pd.Series(np.arange(len(idx), dtype=float), index=idx)
    s = month_end_signal(flag)
    assert s.loc[:"2021-01-28"].isna().all()
    jan_end = flag.loc["2021-01-29"]
    assert (s.loc["2021-01-29":"2021-02-25"] == jan_end).all()
    assert s.loc["2021-02-26"] == flag.loc["2021-02-26"]


def test_short_accounting():
    idx = pd.bdate_range("2021-01-01", periods=4)
    df = pd.DataFrame({"open": [100, 100, 110, 110.0], "irx": 2.52}, index=idx)
    pos = pd.Series([-1.0, -1.0, -1.0, -1.0], index=idx)
    r = ls_returns(pos, df, cost=0.0, borrow=0.0252)
    rf = 0.0252 / 252
    # short from the open of day 1: day 1 loses 10% on the short, earns T-bills, pays borrow
    assert abs(r["ret"].iloc[1] - (-0.10 + rf - 0.0252 / 252)) < 1e-12


def test_updown_state_keeps_position_between_signals():
    idx = pd.bdate_range("2021-01-01", periods=6)
    up = pd.Series([0, 0, 0, 1, 0, 0], index=idx).astype(bool)
    down = pd.Series([0, 1, 0, 0, 0, 1], index=idx).astype(bool)
    assert updown_state(up, down, -1.0).tolist() == [1, -1, -1, 1, 1, -1]
