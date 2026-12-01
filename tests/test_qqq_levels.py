import json
import sqlite3
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from horizon_trader.intraday import qqq_levels as levels
from horizon_trader.ops.jobs import NY, is_trading_day

DAY = date(2026, 11, 18)
OPEN = levels.session_open(DAY)


@pytest.fixture
def daily():
    idx = [ts for ts in pd.date_range("2026-01-01", "2026-11-17") if is_trading_day(ts.date())]
    close = np.linspace(140, 100, len(idx))
    return pd.DataFrame({"close": close, "high": close + 1, "low": close - 1}, index=idx)


@pytest.fixture
def plan(daily):
    return levels.make_plan(DAY, daily, pd.DataFrame(columns=["ticker", "execution_date"]))


@pytest.fixture
def bars():
    frame = pd.DataFrame(
        {
            "ts": pd.date_range(OPEN, periods=181, freq="min"),
            "open": 100.0,
            "close": 100.0,
        }
    )
    frame.loc[:1, "close"] = [98, 99]  # touching a level is not a recovery
    frame.loc[2, "close"] = 100
    frame.loc[148:149, "close"] = [102, 100]
    frame.loc[[33, 180], "open"] = [102, 98]
    return frame


def test_freeze_requires_fresh_consecutive_history(daily):
    splits = pd.DataFrame({"ticker": ["QQQ"], "execution_date": [pd.Timestamp(DAY)]})
    plan = levels.make_plan(DAY, daily, splits)
    assert plan["regime"] == "split_day"
    assert plan["levels"]["prior_high"] == 101
    assert plan["levels"]["control_low"] == pytest.approx(
        100 * daily.low.iloc[-6] / daily.close.iloc[-6]
    )
    for missing in [-1, -5]:
        with pytest.raises(ValueError):
            levels.make_plan(DAY, daily.drop(daily.index[missing]), splits)


def test_reclaims_and_model_costs(plan, bars):
    trades = {t["setup"]: t for t in levels.score(plan, bars)["trades"]}
    assert set(trades) == set(plan["levels"])
    low, high = trades["prior_low"], trades["prior_high"]
    assert low["entry_at"] == (OPEN + 3 * levels.MINUTE).isoformat()
    assert high["entry_at"] == (OPEN + 150 * levels.MINUTE).isoformat()
    assert high["exit_at"] == (OPEN + 180 * levels.MINUTE).isoformat()
    assert low["shares_signed"] == -high["shares_signed"] == 25
    for t in [low, high]:
        assert t["gross_usd"] == 50
        pnl = t["models"]["zero_commission"]["net_usd"]
        assert t["models"]["ibkr_tiered"]["net_usd"] < pnl < 50
        assert t["models"]["zero_worse_fill"]["net_usd"] < pnl
    # Future observations after our exit cannot alter either the trade or its costs.
    extra = bars.iloc[-1:].assign(ts=OPEN + 181 * levels.MINUTE, open=200, close=98)
    assert levels.score(plan, pd.concat([bars, extra])) == levels.score(plan, bars)


def test_boundaries_and_missing_data(plan, bars):
    bars.loc[0, "open"] = 98
    bars.loc[149:150, "close"] = [102, 100]  # reclaim after cutoff
    assert levels.score(plan, bars) == {"status": "no_signal", "trades": []}
    with pytest.raises(ValueError, match="Incomplete"):
        levels.score(plan, bars.drop(index=1))
    assert levels.score(plan | {"regime": "above_or_at_sma"}, pd.DataFrame())["trades"] == []


def test_freeze_retry_and_immutable_score(plan, bars):
    with sqlite3.connect(":memory:") as db:

        def at(day, hour):
            return lambda: datetime(2026, 11, day, hour, tzinfo=NY)

        levels.collect(db, at(17, 20), lambda _: plan)
        levels.collect(db, at(18, 8), lambda _: pytest.fail("already frozen"))
        with pytest.raises(RuntimeError, match="missing file"):

            def missing(*args):
                raise FileNotFoundError("missing file")

            levels.collect(db, at(19, 8), lambda _: plan, missing)
        assert db.execute("SELECT count(*) FROM sessions WHERE outcome IS NULL").fetchone()[0] == 2
        levels.collect(db, at(19, 8), loader=lambda *a: bars, quote_reader=lambda *a: None)
        levels.collect(db, at(19, 8), loader=lambda *a: pytest.fail("already scored"))
        frozen, scored, outcome = db.execute(
            "SELECT frozen_at,scored_at,outcome FROM sessions WHERE day=?", (str(DAY),)
        ).fetchone()
        assert frozen < str(DAY) < scored
        assert json.loads(outcome)["status"] == "scored"
        with pytest.raises(RuntimeError, match="Missed pre-open"):
            levels.collect(db, at(20, 10), loader=lambda *a: bars, quote_reader=lambda *a: None)
        assert db.execute("SELECT count(*) FROM sessions").fetchone()[0] == 2


def test_observed_quote_cannot_look_ahead_or_use_stale_data(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    folder = tmp_path / "live/observations/quotes"
    folder.mkdir(parents=True)
    times = [OPEN - pd.Timedelta(seconds=1), OPEN + pd.Timedelta(seconds=1)]
    df = pd.DataFrame(
        {
            "observed_utc": times,
            "symbol": "QQQ",
            "bid": [99.0, 101.0],
            "ask": [100.0, 102.0],
            "market_data_type": 1,
            "valid_two_sided": True,
        }
    )
    df.to_parquet(folder / f"{DAY}.parquet")
    t = {"entry_at": OPEN.isoformat(), "exit_at": (OPEN + levels.MINUTE).isoformat()}
    levels.attach_quotes(DAY, [t])
    assert t["entry_quote"]["ask"] == 100
    assert t["entry_quote"]["age_seconds"] == 1
    assert t["exit_quote"] is None
