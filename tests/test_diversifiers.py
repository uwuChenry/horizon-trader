"""Diversifier research (research/diversifiers/): no-lookahead and backtester checks. No network."""

import numpy as np
import pandas as pd
import pytest

from horizon_trader.diversifiers import crypto_trend as C
from horizon_trader.diversifiers import etf_cta as X
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import rebalancing as RB
from horizon_trader.diversifiers import st_reversal as SR
from horizon_trader.diversifiers import tug_of_war as TW
from horizon_trader.diversifiers.sim import month_ends, run_weights


def _walk(n: int, cols, seed: int = 0, start: str = "2015-01-02", freq: str = "B"):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq=freq)
    r = rng.normal(0.0003, 0.012, size=(n, len(cols)))
    return pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=cols)


def _no_lookahead(f, data, points):
    full = f(data)
    for t in points:
        cut = f(data.iloc[: t + 1])
        a, b = full.iloc[t], cut.iloc[-1]
        if isinstance(a, pd.Series):
            pd.testing.assert_series_equal(a, b, check_names=False)
        else:
            assert (np.isnan(a) and np.isnan(b)) or a == pytest.approx(b)


def test_crypto_weights_no_lookahead():
    px = _walk(500, ["BTC"], freq="D")["BTC"]
    _no_lookahead(C.target_weights, px, (250, 380, 499))


def test_crypto_run_trades_a_day_late():
    px = pd.Series(
        100.0 * np.cumprod(np.r_[1.0, np.full(9, 1.01)]),
        index=pd.date_range("2020-01-01", periods=10),
    )
    tgt = pd.Series([np.nan, 1.0] + [1.0] * 8, index=px.index)
    r = C.run(px, tgt, cost=0.0, band=0.0)
    # target known at the close of day 1 is traded at the close of day 2: first return on day 3
    assert r.iloc[0] == 0.0 and r.iloc[1] == pytest.approx(0.01)


def test_rebalancing_signals_no_lookahead():
    px = _walk(400, ["SPY", "IEF"], seed=1)
    rets = px.pct_change().fillna(0.0)

    def weight(p):
        rr = p.pct_change().fillna(0.0)
        return RB.strategy_weight(rr["SPY"], rr["IEF"])

    _no_lookahead(weight, px, (100, 250, 399))
    th = RB.threshold_signal(rets["SPY"], rets["IEF"])
    assert th.abs().max() < 0.1


def test_calendar_mod_signs_last_week_and_reversal():
    idx = pd.bdate_range("2024-01-02", "2024-03-29")
    cal = pd.Series(0.01, index=idx)  # stocks overweight all the time
    m = RB.calendar_mod(cal)
    jan = m[idx.month == 1]
    assert (jan.iloc[-5:] == -1).all() and (jan.iloc[1:-5] == 0).all()
    feb_first = m[idx.month == 2].iloc[0]
    assert feb_first == 1  # reversal on the first day of the next month


def test_etf_cta_targets_no_lookahead():
    px = _walk(700, list("ABCD"), seed=2)
    rf = pd.Series(0.0001, index=px.index)

    full = X.target_weights(px, rf, "MOP")
    for d in full.index[-3:]:
        cut = X.target_weights(px.loc[:d], rf, "MOP")
        pd.testing.assert_series_equal(full.loc[d], cut.loc[d])


def test_overnight_signal_no_lookahead():
    c = _walk(120, list("XYZ"), seed=3)
    o = c * (1 + np.random.default_rng(4).normal(0, 0.003, c.shape))

    def sig(cc):
        return TW.overnight_signal(o.loc[cc.index], cc)

    _no_lookahead(sig, c, (40, 80, 119))


def test_reversal_targets_long_losers_short_winners():
    idx = pd.bdate_range("2024-01-01", periods=3)
    sig = pd.DataFrame([np.arange(100.0)] * 3, index=idx, columns=[f"S{i}" for i in range(100)])
    tw = SR.targets_from(sig, idx[:1], n=5)
    row = tw.iloc[0]
    assert row[[f"S{i}" for i in range(5)]].eq(0.2).all()
    assert row[[f"S{i}" for i in range(95, 100)]].eq(-0.2).all()
    assert row.sum() == pytest.approx(0.0)


def test_run_weights_matches_buy_and_hold_and_trades_next_open():
    c = _walk(300, ["A", "B"], seed=5)
    o = c.shift(1).fillna(c.iloc[0]) * 1.001
    tw = pd.DataFrame({"A": [1.0], "B": [0.0]}, index=[c.index[10]])
    r, turn = run_weights(tw, o, c, slippage=0.0, borrow=0.0, sell_fee=0.0)
    assert r.index[0] == c.index[11]  # traded at the next session's open
    assert (1 + r).prod() == pytest.approx(c["A"].iloc[-1] / o["A"].iloc[11])
    assert turn.iloc[0] == pytest.approx(1.0)


def test_run_weights_short_and_costs():
    c = _walk(200, ["A", "B"], seed=6)
    tw = pd.DataFrame({"A": 0.5, "B": -0.5}, index=month_ends(c.index))
    r0, _ = run_weights(tw, c, c, slippage=0.0, borrow=0.0, sell_fee=0.0)
    r1, _ = run_weights(tw, c, c, slippage=0.001, borrow=0.02, sell_fee=0.0)
    assert (r1 <= r0 + 1e-12).all() and r1.sum() < r0.sum()


def test_evaluate_independent_candidate():
    idx = pd.bdate_range("2015-01-01", periods=1500)
    rng = np.random.default_rng(7)
    book = pd.Series(rng.normal(0.0004, 0.006, len(idx)), index=idx)
    zero = pd.Series(0.0, index=idx)
    streams = pd.DataFrame({"book": book, "orb": zero, "qqq_noise": zero, "rf": zero})
    cand = pd.Series(rng.normal(0.0004, 0.006, len(idx)), index=idx)  # independent, positive
    v = E.evaluate(cand, streams, "x")
    assert abs(v.checks["corr_book_daily"]) < 0.1
    assert E.tail_beta(book, book) == pytest.approx(1.0)
    assert v.checks["k"] == pytest.approx(0.5, rel=0.15)


def test_donchian_position_no_lookahead_and_rules():
    from horizon_trader.diversifiers.crypto_donchian import donchian_position

    px = _walk(400, ["BTC"], seed=8, freq="D")["BTC"]
    _no_lookahead(lambda p: donchian_position(p, 20), px, (100, 250, 399))
    up = pd.Series(
        np.r_[np.full(10, 100.0), 101, 102, 103, 90, 89],
        index=pd.date_range("2024-01-01", periods=15),
    )
    pos = donchian_position(up, 5)
    assert pos.iloc[10] == 1.0  # new 5-day closing high
    assert pos.iloc[13] == 0.0  # close below the ratcheted midpoint stop


def test_dollar_hedge_ratio_no_lookahead_and_clipped():
    from horizon_trader.diversifiers.dollar_hedge import hedge_ratio

    rng = np.random.default_rng(9)
    idx = pd.bdate_range("2015-01-01", periods=600)
    u = pd.Series(rng.normal(0, 0.004, 600), index=idx)
    b = -0.5 * u + pd.Series(rng.normal(0, 0.004, 600), index=idx)
    h_full, _ = hedge_ratio(b, u)
    for d in h_full.index[-3:]:
        h_cut, _ = hedge_ratio(b.loc[:d], u.loc[:d])
        assert h_cut.loc[d] == pytest.approx(h_full.loc[d])
    assert h_full.between(0, 1).all() and h_full.iloc[-1] == pytest.approx(0.5, abs=0.2)


def test_fx_carry_ties_share_the_leg():
    from horizon_trader.diversifiers.fx_carry import _leg

    x = pd.Series({"A": 3.0, "B": 2.0, "C": 0.0, "D": 0.0, "E": 0.0, "F": 0.0})
    short = _leg(x, 2, largest=False)
    assert sorted(short.index) == ["C", "D", "E", "F"] and short.sum() == pytest.approx(1.0)
    long = _leg(x, 2, largest=True)
    assert long.to_dict() == {"A": 0.5, "B": 0.5}


def test_ear_classification_uses_only_earlier_events():
    from horizon_trader.diversifiers.ear_drift import classify

    dates = pd.bdate_range("2023-01-02", periods=400)
    ev = pd.DataFrame(
        {"ticker": "X", "pos": range(400), "date": dates, "ear": np.linspace(-0.05, 0.05, 400)}
    )
    out = classify(ev)
    assert (out["side"].iloc[:200] == 0).all()  # not enough history yet
    assert out["side"].iloc[-1] == 1  # the largest EAR so far is in the top 20%


def test_insider_cluster_needs_two_owners():
    from horizon_trader.diversifiers.insider_buys import cluster_events

    p = pd.DataFrame(
        {
            "symbol": ["AAA", "AAA", "BBB", "AAA"],
            "owner": ["o1", "o2", "o1", "o3"],
            "date": pd.to_datetime(["2024-01-02", "2024-01-20", "2024-01-05", "2024-02-10"]),
        }
    )
    ev = cluster_events(p)
    assert ev["symbol"].tolist() == ["AAA"]  # BBB has one owner; AAA's 2nd cluster is < 90d
    assert ev["date"].iloc[0] == pd.Timestamp("2024-01-20")


def test_financing_aware_d1_charges_only_deployed_capital():
    idx = pd.bdate_range("2020-01-01", periods=500)
    rf = pd.Series(0.04 / 252, index=idx)
    held = pd.Series(np.r_[np.ones(50), np.zeros(450)], index=idx)  # invested 10% of days
    r = held * 0.001 + pd.Series(np.random.default_rng(10).normal(0, 1e-4, 500), index=idx)
    legacy = E.stats(r, rf)["Sharpe"]
    aware = E.stats(r, rf, exposure=held)["Sharpe"]
    neutral = E.stats(r, rf, dollar_neutral=True)["Sharpe"]
    assert legacy < 0 < aware <= neutral


def test_overlay_financing_charges_d3_only_for_borrowed_exposure():
    idx = pd.bdate_range("2015-01-01", periods=1500)
    rng = np.random.default_rng(11)
    book = pd.Series(rng.normal(0.0004, 0.006, len(idx)), index=idx)
    zero = pd.Series(0.0, index=idx)
    rf = pd.Series(0.03 / 252, index=idx)
    streams = pd.DataFrame({"book": book, "orb": zero, "qqq_noise": zero, "rf": rf})
    cand = pd.Series(rng.normal(0.0003, 0.006, len(idx)), index=idx)
    ones = pd.Series(1.0, index=idx)
    old = E.evaluate(cand, streams, "x", exposure=ones, overlay_financing=False)
    new = E.evaluate(cand, streams, "x", exposure=ones)
    neutral = E.evaluate(cand, streams, "x", dollar_neutral=True)
    legacy = E.evaluate(cand, streams, "x")
    combo = [v.checks["combo_sharpe_h1_h2"][0] for v in (old, new, neutral, legacy)]
    assert combo[1] < combo[0]  # amendment 3: the overlay pays T-bill + 1.5% while it holds
    assert combo[2] == pytest.approx(combo[0])  # dollar-neutral: nothing to finance
    assert combo[3] == pytest.approx(combo[0])  # no financing arguments: old D3 unchanged
    assert new.checks["D2"] == old.checks["D2"]


def test_run_weights_reports_long_exposure_held_overnight():
    c = _walk(120, ["A", "B"], seed=12)
    tw = pd.DataFrame({"A": [0.6, 0.0], "B": [-0.4, 0.0]}, index=[c.index[10], c.index[60]])
    r, turn, x = run_weights(tw, c, c, slippage=0.0, borrow=0.0, sell_fee=0.0, with_exposure=True)
    r2, _ = run_weights(tw, c, c, slippage=0.0, borrow=0.0, sell_fee=0.0)
    pd.testing.assert_series_equal(r, r2)
    assert x.iloc[0] == 0.0  # nothing held into the first trade day
    assert x.iloc[1] == pytest.approx(0.6, rel=0.05)  # only the long leg, drifted a day
    assert (x.loc[c.index[62] :] == 0.0).all()  # flat after the exit at the open of day 61


def test_month_end_mask_marks_last_two_sessions():
    from horizon_trader.diversifiers.month_end_treasuries import month_end_mask

    # the repo's NYSE holiday list covers 2026-27, which completes an unfinished final month
    idx = pd.bdate_range("2026-01-02", "2026-03-30")
    m = month_end_mask(idx, 2)
    jan = m[idx.month == 1]
    assert jan.iloc[-2:].all() and not jan.iloc[:-2].any()
    # data end on Mon 2026-03-30; March's last sessions are the 30th and 31st
    assert m.loc["2026-03-30"] and not m.loc["2026-03-27"]
    placebo = month_end_mask(idx, 2, offset=10)
    assert not (placebo & m).any()


def test_treasury_calendar_schedule_merges_and_skips_holidays():
    from datetime import date

    from horizon_trader.diversifiers.treasury_calendar import schedule

    s = schedule(date(2026, 11, 24), months=3)
    first = s.iloc[0]
    # Thanksgiving 2026-11-26: month-end window = Nov 27 + Nov 30, bought at the close of Nov 25
    assert (
        str(first["buy at close"]) == "2026-11-25" and str(first["sell at close"]) == "2026-11-30"
    )
    jan = s[s["why"].str.contains("FOMC") & s["why"].str.contains("month-end")].iloc[0]
    assert str(jan["buy at close"]) == "2027-01-25" and jan["sessions held"] == 4
