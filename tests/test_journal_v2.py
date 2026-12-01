"""Journal v2: tomorrow facts, base rates, the vote, a full fake run and scoring."""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest
from test_journal import FakeMarket

from horizon_trader.agents import journal_v2 as J2
from horizon_trader.agents import prompts_v2 as P2
from horizon_trader.agents import tomorrow as T

HOL = {date(2026, 11, 26), date(2026, 12, 25)}


def test_calendar_facts_around_thanksgiving_fomc_and_month_turn():
    cal = T.calendar_facts(date(2026, 11, 24), HOL, {date(2026, 11, 27)}, [])
    assert cal["next_session"] == "2026-11-25" and cal["next_is_pre_holiday"]
    cal = T.calendar_facts(date(2026, 11, 25), HOL, {date(2026, 11, 27)}, [])
    assert cal["next_session"] == "2026-11-27" and cal["next_is_early_close"]
    assert not cal["next_is_pre_holiday"] and cal["calendar_days_to_next"] == 2
    cal = T.calendar_facts(date(2026, 12, 8), HOL, set(), [date(2026, 12, 9)])
    assert cal["fomc_next"] and cal["next_weekday"] == "Wednesday"
    assert T.calendar_facts(date(2026, 11, 30), HOL, set(), [])["next_turn_of_month"]
    assert T.calendar_facts(date(2026, 12, 17), HOL, set(), [])["next_is_monthly_opex"]


def test_intraday_facts():
    bars = pd.DataFrame({"open": [100.0, 101.0], "high": [101.0, 103.0], "low": [99.0, 100.0],
                         "close": [101.0, 102.0], "volume": [10.0, 30.0]})  # fmt: skip
    f = T.intraday_facts(bars, 98.0)
    assert f["gap_pct"] == pytest.approx((100 / 98 - 1) * 100)
    assert f["since_open_pct"] == pytest.approx(2.0)
    assert f["range_position"] == pytest.approx(0.75)
    assert T.intraday_facts(pd.DataFrame(), 98.0) is None


def test_session_flags_describe_the_next_session():
    idx = pd.DatetimeIndex([d for d in pd.bdate_range("2026-11-16", "2026-12-04")
                            if d != pd.Timestamp("2026-11-26")])  # fmt: skip
    f = T.session_flags(idx, [date(2026, 11, 18)])
    assert f.loc["2026-11-24", "pre_holiday"] and not f.loc["2026-11-23", "pre_holiday"]
    assert f.loc["2026-11-17", "fomc"] and not f.loc["2026-11-18", "fomc"]
    assert f.loc["2026-11-27", "turn_of_month"]  # next session Nov 30 = last of the month


def test_base_rates_condition_on_todays_move():
    idx = pd.bdate_range("2014-01-01", periods=600)
    steps = np.where(np.arange(600) % 2 == 0, 1.008, 1 / 1.008)  # +0.8%, -0.79%, ...
    close = pd.Series(100 * np.cumprod(steps), index=idx)
    vix = pd.Series(18.0, index=idx)
    cal = T.calendar_facts(idx[-1].date(), set(), set(), [])
    up_day = T.base_rates(close, vix, [], today_pct=0.8, vix_now=18.0, cal=cal)
    down_day = T.base_rates(close, vix, [], today_pct=-0.79, vix_now=18.0, cal=cal)
    assert up_day.iloc[0]["up %"] == pytest.approx(50, abs=1)
    assert up_day.iloc[1]["up %"] == 0 and down_day.iloc[1]["up %"] == 100
    assert "both of the above" in set(up_day["condition"])


def _decision(p: int, direction: str) -> dict:
    return {"bull_case": "b", "bear_case": "b", "key_drivers": ["x"], "would_change_mind": "y",
            "forecasts": [{"ticker": t, "horizon_days": h, "p_up": p, "direction": direction}
                          for t, h in P2.MANDATORY]}  # fmt: skip


def test_vote_needs_both_models_to_agree():
    v = J2.vote({"astra": _decision(60, "up"), "claude": _decision(55, "up")})
    assert v[("QQQ", 1)]["direction"] == "up" and v[("QQQ", 1)]["p_up"] == 57.5
    v = J2.vote({"astra": _decision(60, "up"), "claude": _decision(40, "down")})
    assert v[("QQQ", 1)]["direction"] == "none" and v[("QQQ", 1)]["p_up"] == 50
    v = J2.vote({"astra": _decision(60, "up"), "claude": None})
    assert v[("SPY", 5)]["direction"] == "none" and v[("SPY", 5)]["p_up"] is None
    assert set(v[("SPY", 5)]["by_model"]) == {"astra"}


def test_validate_flags_missing_and_inconsistent_calls():
    d = _decision(60, "down")
    d["forecasts"] = d["forecasts"][1:]
    probs = J2.validate(d)
    assert "missing SPY 1d" in probs and any("direction down vs p_up 60" in p for p in probs)


def test_claude_cmd_sets_effort_and_tools():
    cmd = J2.claude_cmd("claude-opus-5-5", "max", False, {"type": "object"})
    assert cmd[cmd.index("--effort") + 1] == "max" and cmd[cmd.index("--tools") + 1] == ""
    assert "--json-schema" in cmd
    web = J2.claude_cmd("claude-opus-5-5", "max", True, None)
    assert "WebSearch,WebFetch" in web


def test_full_run_writes_votes_and_never_rebuilds(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    calls = []

    def runner(prompt, model, effort, web, schema):
        calls.append((model, effort, web, schema is not None, prompt))
        if schema is None:
            return {"result": f"report by {model}"}
        p, d = (61, "up") if model.startswith("gpt") else (57, "up")
        return {"result": "", "structured_output": _decision(p, d)}

    market = FakeMarket()

    def bars(sym, today):
        return pd.DataFrame({"open": [100.0], "high": [101.0], "low": [99.0], "close": [100.5],
                             "volume": [1000.0]})  # fmt: skip

    rec = J2.run("2026-11-05", market, runner=runner, bars=bars, daily=market.data)
    assert rec["vote"]["QQQ_1"]["direction"] == "up" and rec["vote"]["QQQ_1"]["p_up"] == 59
    assert len(calls) == 5  # 3 analysts + 2 forecasters (the recap merged into news)
    forecasters = {(m, e) for m, e, _, s, _ in calls if s}
    assert forecasters == {("gpt-6.2-astra", "xhigh"), ("claude-opus-5-5", "max")}
    assert {(m, e) for m, e, _, s, _ in calls if not s} == {("gpt-6.2-sol", "high")}  # analysts
    web = {m for m, _, w, s, _ in calls if w}
    assert web == {"gpt-6.2-sol", "gpt-6.2-astra", "claude-opus-5-5"}
    assert sum(w for _, _, w, _, _ in calls) == 4  # news, earnings, both forecasters
    forecaster_prompts = [p for _, _, _, s, p in calls if s]
    assert all("Tomorrow facts" in p and "Market analyst" in p for p in forecaster_prompts)
    day = tmp_path / "journal" / "v2" / "days" / "2026-11-05"
    assert (day / "tomorrow.md").exists() and (day / "raw" / "forecaster_claude.json").exists()
    assert sorted(p.stem for p in (day / "reports").glob("*.md")) == ["earnings", "market", "news"]
    fc = pd.read_csv(tmp_path / "journal" / "v2" / "forecasts.csv")
    assert len(fc) == 18 and set(fc["source"]) == {"astra", "claude", "vote"}
    summ = json.loads((tmp_path / "journal" / "v2" / "summary.json").read_text())
    assert {r["source"] for r in summ["rows"]} == {"astra", "claude", "vote"}
    assert {(r["segment"], r["segment_start"]) for r in summ["rows"]} == {
        (J2.P.prompt_sha(), "2026-11-05")
    }  # one scorecard per test segment
    assert J2.read_vote("2026-11-05")["prompt_sha"] == P2.prompt_sha()
    with pytest.raises(SystemExit, match="never rebuilt"):
        J2.run("2026-11-05", market, runner=runner, bars=bars, daily=market.data)


def test_a_failed_forecaster_means_no_vote_but_the_other_is_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))

    def runner(prompt, model, effort, web, schema):
        if schema is None:
            return {"result": "report"}
        if model.startswith("claude"):
            raise RuntimeError("claude -p exit 1")
        return {"result": "", "structured_output": _decision(62, "up")}

    market = FakeMarket()
    rec = J2.run("2026-11-05", market, runner=runner, bars=lambda s, t: pd.DataFrame(),
                 daily=market.data)  # fmt: skip
    assert rec["vote"]["QQQ_1"]["direction"] == "none" and "claude" in rec["errors"]
    fc = pd.read_csv(tmp_path / "journal" / "v2" / "forecasts.csv")
    assert set(fc["source"]) == {"astra", "vote"}


def test_a_failed_analyst_is_recorded_and_the_forecasters_still_run(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    seen = []

    def runner(prompt, model, effort, web, schema):
        if schema is None and web:
            raise RuntimeError("codex exec exit 1: You've hit your usage limit")
        if schema is None:
            return {"result": "market report"}
        seen.append(prompt)
        return {"result": "", "structured_output": _decision(58, "up")}

    market = FakeMarket()
    rec = J2.run("2026-11-05", market, runner=runner, bars=lambda s, t: pd.DataFrame(),
                 daily=market.data)  # fmt: skip
    assert set(rec["errors"]) == {"analyst_news", "analyst_earnings"}
    assert rec["vote"]["QQQ_1"]["direction"] == "up" and len(seen) == 2
    assert "This report is missing" in seen[0] and "market report" in seen[0]
