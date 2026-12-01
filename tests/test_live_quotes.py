"""Live prices for the dashboard (dashboard.live_quotes) and how the Live pages lay them over the
ledgers' own marks. No network: a fake getter stands in for Alpaca."""

import pandas as pd
import pytest

from horizon_trader.dashboard import live_quotes as Q
from horizon_trader.dashboard import live_view as V

NY = "America/New_York"
ENV = {"ALPACA_API_KEY": "PKTEST", "ALPACA_SECRET_KEY": "s"}


def at(stamp: str) -> pd.Timestamp:
    return pd.Timestamp(stamp, tz=NY)


def utc(stamp: str) -> str:
    return at(stamp).tz_convert("UTC").isoformat().replace("+00:00", "Z")


def snap(trade=None, trade_px=100.0, day=None, day_close=101.0, prev=None, prev_close=99.0):
    out = {}
    if trade:
        out["latestTrade"] = {"t": utc(trade), "p": trade_px}
    if day:
        out["dailyBar"] = {"t": utc(f"{day} 00:00"), "c": day_close}
    if prev:
        out["prevDailyBar"] = {"t": utc(f"{prev} 00:00"), "c": prev_close}
    return out


def test_in_session_the_real_time_iex_trade_wins():
    iex = snap("2026-12-01 14:50:01", 738.9)
    sip = snap("2026-12-01 14:35", 737.0, day="2026-12-01", prev="2026-11-30")
    m = Q.stock_mark(iex, sip, at("2026-12-01 14:50:30"))
    assert m["price"] == 738.9 and m["source"] == "Alpaca IEX, real time"
    assert m["date"] == "2026-12-01" and m["live"] is True


def test_iex_prints_outside_the_session_are_not_used():
    sip = snap("2026-12-01 09:31", 50.0, day="2026-12-01", prev="2026-11-30", prev_close=49.0)
    pre = snap("2026-12-01 08:15", 55.0)  # a pre-market IEX print
    assert Q.stock_mark(pre, sip, at("2026-12-01 09:45"))["price"] == 50.0  # delayed SIP instead
    # before the open: today's daily bar is pre-market only, so yesterday's official close
    early = snap("2026-12-01 08:00", 51.0, day="2026-12-01", prev="2026-11-30", prev_close=49.0)
    m = Q.stock_mark(pre, early, at("2026-12-01 08:30"))
    assert m["price"] == 49.0 and m["source"] == "Alpaca SIP close"
    assert m["time"].startswith("2026-11-30T16:00")


def test_after_the_close_delayed_trade_then_the_official_close():
    iex = snap("2026-12-01 16:30", 70.0)  # after-hours print
    sip = snap("2026-12-01 15:52", 68.0, day="2026-12-01", day_close=68.5, prev="2026-11-30")
    assert Q.stock_mark(iex, sip, at("2026-12-01 16:08"))["price"] == 68.0
    later = snap("2026-12-01 16:40", 69.9, day="2026-12-01", day_close=68.5, prev="2026-11-30")
    m = Q.stock_mark(iex, later, at("2026-12-01 16:45"))
    assert m["price"] == 68.5 and m["source"] == "Alpaca SIP close"
    # the weekend: Friday's daily bar is the newest finished session
    fri = snap("2026-12-04 17:00", 1.0, day="2026-12-04", day_close=72.0, prev="2026-12-03")
    assert Q.stock_mark(None, fri, at("2026-12-06 11:00"))["price"] == 72.0


def test_early_close_days_end_the_session_at_13():
    iex = snap("2026-11-27 13:05", 80.0)
    sip = snap("2026-11-27 12:59", 79.0, day="2026-11-27", day_close=79.5, prev="2026-11-26")
    assert Q.stock_mark(iex, sip, at("2026-11-27 13:10"))["price"] == 79.0  # IEX print is late
    m = Q.stock_mark(iex, sip, at("2026-11-27 14:00"))
    assert m["price"] == 79.5 and m["time"].startswith("2026-11-27T13:00")


def test_option_mid_needs_both_sides():
    quote = {"latestQuote": {"bp": 11.9, "ap": 12.2, "t": utc("2026-12-01 14:47")}}
    assert Q.option_mark(quote)["price"] == pytest.approx(12.05)
    no_bid = {"latestQuote": {"bp": 0, "ap": 0.05, "t": utc("2026-12-01 14:47")}}
    assert Q.option_mark(no_bid) is None and Q.option_mark(None) is None


def test_keys_use_paper_pairs_only_and_the_switch():
    env = {"ALPACA_MOMENTUM_API_KEY": "PKM", "ALPACA_MOMENTUM_SECRET_KEY": "x",
           "ALPACA_API_KEY": "AKLIVE", "ALPACA_SECRET_KEY": "y"}  # fmt: skip
    assert Q.keys(env) == ("PKM", "x")  # a live (AK) pair is never used
    assert Q.keys(ENV) == ("PKTEST", "s") and Q.keys({}) is None
    assert Q.enabled(ENV) and not Q.enabled(ENV | {"HT_LIVE_QUOTES": "0"}) and not Q.enabled({})
    assert Q.marks(["SPY"], env=ENV | {"HT_LIVE_QUOTES": "0"}) is None


def test_marks_batch_stocks_and_options_and_reuse_the_answer():
    Q.clear_cache()
    calls = []

    def get(path, params, auth):
        calls.append((path, params["feed"], params["symbols"]))
        assert auth == ("PKTEST", "s")
        if path.startswith("/v1beta1/options"):
            return {"snapshots": {"QQQ261218C00600000": {"latestQuote": {
                "bp": 2.0, "ap": 2.2, "t": utc("2026-12-01 14:40")}}}}  # fmt: skip
        trade = "2026-12-01 14:41" if params["feed"] == "iex" else "2026-12-01 14:26"
        return {"SPY": snap(trade, 740.0 if params["feed"] == "iex" else 739.0)}

    now = at("2026-12-01 14:42")
    got = Q.marks(["SPY", "NOPE", "QQQ261218C00600000"], now=now, env=ENV, get=get)
    assert got["SPY"]["price"] == 740.0 and "NOPE" not in got
    assert got["QQQ261218C00600000"]["price"] == pytest.approx(2.1)
    assert sorted(c[1] for c in calls) == ["delayed_sip", "iex", "indicative"]
    assert Q.marks(["SPY", "NOPE"], now=now, env=ENV, get=get) == {"SPY": got["SPY"]}
    assert len(calls) == 3  # within the TTL nothing is asked again, unknown symbols included
    Q.clear_cache()


def test_a_failing_feed_leaves_the_ledger_marks():
    Q.clear_cache()
    calls = []

    def down(path, params, auth):
        calls.append(path)
        raise TimeoutError("timed out")

    assert Q.marks(["SPY", "IEF"], env=ENV, get=down) == {}
    assert Q.marks(["SPY"], env=ENV, get=down) == {} and len(calls) == 1  # not retried at once
    Q.clear_cache()


def test_overlay_replaces_same_day_or_older_marks_only():
    marks = {
        "SPY": {"price": 700.0, "date": "2026-11-30", "source": "ledger"},
        "IEF": {"price": 90.0, "date": "2026-12-02", "source": "ledger"},
    }
    live = {s: {"price": 1.0, "date": "2026-12-01", "time": "t", "source": "x", "live": True}
            for s in ("SPY", "IEF", "QQQ261218C00600000", "TLT")}  # fmt: skip
    out = V.overlay_marks(marks, live, ["SPY", "IEF", "QQQ261218C00600000"])
    assert out["SPY"]["price"] == 1.0 and out["IEF"]["price"] == 90.0
    assert out["QQQ261218C00600000"]["live"] and "TLT" not in out  # only the asked symbols


def test_live_equity_is_cash_plus_holdings_with_the_option_multiplier():
    marks = {"SPY": {"price": 700.0}, "SPY261218C00770000": {"price": 2.5}}
    holdings = {"SPY": 2.0, "SPY261218C00770000": 1}
    assert V.live_equity(100.0, holdings, marks) == pytest.approx(100 + 1400 + 250)
    assert V.live_equity(100.0, holdings | {"IEF": 1.0}, marks) is None
