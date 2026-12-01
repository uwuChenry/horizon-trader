"""The dashboard API: every page's endpoint on synthetic bundles, studies and ledgers."""

import json

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from horizon_trader import config  # noqa: E402
from horizon_trader.backtest import bundle  # noqa: E402
from horizon_trader.dashboard import bars, server  # noqa: E402
from horizon_trader.dashboard.routes import backtests  # noqa: E402
from horizon_trader.results.catalog import write_manifest  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    data, repo = tmp_path / "data", tmp_path / "repo"
    data.mkdir()
    monkeypatch.setenv("HT_DATA_DIR", str(data))
    monkeypatch.setattr(config, "REPO_ROOT", repo)
    backtests.load.cache_clear()
    backtests.headline.cache_clear()
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2023-01-02", periods=300)
    equity = pd.Series(10_000 * np.cumprod(1 + rng.normal(0.0005, 0.01, 300)), index=idx)
    t0 = pd.Timestamp("2023-01-03 09:40", tz="America/New_York")
    n = 120
    pnl = rng.normal(5, 40, n)
    trades = pd.DataFrame(
        {
            "entry_time": [t0 + pd.Timedelta(days=2 * i) for i in range(n)],
            "exit_time": [t0 + pd.Timedelta(days=2 * i, hours=3) for i in range(n)],
            "symbol": rng.choice(["AAA", "BBB", "CCC"], n),
            "side": rng.choice([1, -1], n),
            "qty": 100.0,
            "entry_px": 50.0,
            "exit_px": 50.0 + pnl / 100,
            "gross": pnl + 2,
            "costs": 2.0,
            "pnl": pnl,
            "R": pnl / 50,
            "exit_reason": rng.choice(["stop", "close"], n),
            "mae_R": rng.uniform(0, 1, n),
            "mfe_R": rng.uniform(0, 2, n),
            "relvol": rng.uniform(1, 40, n),
            "rank": 1,
        }
    )
    meta = {"strategy": "test", "oos_start": "2023-09-01", "caveats": ["synthetic data"]}
    holdings = pd.DataFrame(
        {
            "date": idx.repeat(2),
            "ticker": ["AAA", "BBB"] * len(idx),
            "shares": 10.0,
            "price": 50.0,
            "value": 500.0,
            "weight": 0.05,
        }
    )
    bundle.save_run(
        "synthetic A", equity, trades, meta, equity * 1.01, tables={"holdings": holdings}
    )
    bundle.save_run("synthetic B", equity * 1.1, trades.head(10), meta | {"strategy": "other"})

    study = repo / "research" / "demo"
    study.mkdir(parents=True)
    (study / "README.md").write_text(
        "# Demo study\n\nSee [the protocol](protocol.md) and https://arxiv.org/abs/1.\n",
        encoding="utf-8",
    )
    (study / "protocol.md").write_text("# Protocol\n", encoding="utf-8")
    pd.DataFrame({"date": idx[:5], "equity": [1.0, 1.1, 1.2, 1.1, 1.3]}).to_csv(
        study / "equity.csv", index=False
    )
    write_manifest(
        study / "result.json",
        id="research:demo",
        name="Demo study",
        kind="research",
        status="dead",
        verdict="Loses after costs.",
        tags=["orb"],
        include=["*.md", "*.csv"],
    )

    live = data / "live" / "book_shadow"
    live.mkdir(parents=True)
    pd.DataFrame({"date": idx[:4].strftime("%Y-%m-%d"), "equity": [5000, 5010, 4990, 5020],
                  "cash": 100.0}).to_csv(live / "equity.csv", index=False)  # fmt: skip
    (live / "state.json").write_text(
        json.dumps({"cash": 100.0, "holdings": {"SPY": 2.0}, "pending": []}), encoding="utf-8"
    )
    return TestClient(server.create_app(static=tmp_path / "no_dist"))


def test_backtest_list_detail_trades_and_compare(client):
    runs = client.get("/api/backtests").json()["runs"]
    assert [r["name"] for r in runs] == ["synthetic B", "synthetic A"]  # newest first
    rid = runs[1]["run_id"]
    assert runs[1]["holdings"] and np.isfinite(runs[1]["Sharpe"])

    d = client.get(f"/api/backtests/{rid}").json()
    assert d["meta"]["caveats"] == ["synthetic data"] and d["trades"] == 120
    assert len(d["equity"]) == 300 and len(d["benchmark"]) == 300
    assert d["monthly"]["months"][0] == "Jan" and d["split"]["columns"][0] == "index"
    times = [p["t"] for p in d["costs"]["net"]]
    assert times == sorted(set(times))  # charts need strictly rising times

    t = client.get(f"/api/backtests/{rid}/trades").json()
    assert t["trades"]["total"] == 120 and "relative volume" in t["dimensions"]
    assert sum(t["streaks"]["win"]) + sum(t["streaks"]["loss"]) > 0

    c = client.get(f"/api/backtests/compare?ids={runs[0]['run_id']},{rid}").json()
    assert [r["name"] for r in c["runs"]] == ["synthetic B", "synthetic A"]
    assert c["runs"][0]["growth"][0]["v"] == pytest.approx(1.0)

    h = client.get(f"/api/backtests/{rid}/holdings?date=2023-03-04").json()
    assert h["date"] == "2023-03-03"  # a Saturday snaps to the previous trading day
    assert h["positions"]["total"] == 2 and h["cash_weight"] == pytest.approx(0.9)
    assert client.get(f"/api/backtests/{runs[0]['run_id']}/holdings").status_code == 404
    assert client.get("/api/backtests/nope").status_code == 404


def test_studies_docs_files_and_papers(client):
    s = client.get("/api/studies").json()
    assert s["problems"] == [] and s["studies"][0]["status"] == "dead"
    d = client.get("/api/studies/demo").json()
    assert d["report"]["ref"] == "research/demo/README.md"
    assert [x["name"] for x in d["docs"]] == ["protocol.md"]
    assert [a["ref"] for a in d["artifacts"]] == ["research/demo/equity.csv"]
    doc = client.get("/api/doc?ref=research/demo/protocol.md").json()
    assert doc["study"] == "demo" and doc["title"] == "Protocol"
    eq = client.get("/api/files/equity?ref=research/demo/equity.csv").json()
    assert len(eq["series"][0]["points"]) == 5
    assert client.get("/api/files/table?ref=research/demo/equity.csv").json()["total"] == 5
    assert client.get("/api/papers").json()["rows"][0][1] == "https://arxiv.org/abs/1"


@pytest.mark.parametrize(
    "ref", ["research/../pyproject.toml", "research/demo/../../../x.csv", "data:../x.csv"]
)
def test_file_refs_cannot_escape_research_or_data(client, ref):
    assert client.get(f"/api/files/raw?ref={ref}").status_code in {400, 404}


def test_live_ledger_and_health(client):
    live = client.get("/api/live/summary").json()
    (head,) = live["ledgers"]
    assert head["kind"] == "shadow" and head["return"] == pytest.approx(0.004)
    assert head["day_pnl"] == pytest.approx(30) and head["open_positions"] == 1
    assert "positions" not in head  # the summary stays small: details load per ledger
    names = [h["name"] for h in live["health"]]
    assert "book_shadow ledger" in names and "IB Gateway" in names
    assert live["kill_switch"] is False
    assert client.get("/api/live").json()["ledgers"][0]["name"] == "book_shadow"
    ledger = client.get("/api/live/ledgers/book_shadow").json()
    (pos,) = ledger["positions"]
    assert pos["symbol"] == "SPY" and pos["last"] is None and pos["avg_cost"] is None
    assert ledger["daily_pnl"][-1]["v"] == pytest.approx(30) and ledger["trades"] is None
    assert client.get("/api/live/ledgers/nope").status_code == 404
    assert client.get("/api/live/ledgers/..%2Flive").status_code == 404


def test_live_prices_mark_the_summary_and_the_ledger(client, monkeypatch):
    from horizon_trader.dashboard import live_quotes

    assert client.get("/api/live/summary").json()["ledgers"][0]["live"] is None  # quotes off
    asked = []

    def fake(symbols, **kw):
        asked.append(sorted(set(symbols)))
        return {"SPY": {"price": 2500.0, "date": "2026-12-01", "time": "2026-12-01T14:50:00-05:00",
                        "source": "Alpaca IEX, real time", "live": True}}  # fmt: skip

    monkeypatch.setattr(live_quotes, "marks", fake)
    (head,) = client.get("/api/live/summary").json()["ledgers"]
    live = head["live"]
    assert live["equity"] == pytest.approx(100 + 2 * 2500) and live["change"] == pytest.approx(80)
    assert live["return"] == pytest.approx(0.02) and live["since"] == head["end"]
    assert live["asof"] == "2026-12-01T14:50:00-05:00" and live["live_symbols"] == 1
    assert asked == [["SPY"]]  # holdings and benchmarks, one fetch for every ledger
    ledger = client.get("/api/live/ledgers/book_shadow").json()
    (pos,) = ledger["positions"]
    assert pos["last"] == 2500.0 and pos["mark_live"] and pos["mark_source"].startswith("Alpaca")
    assert pos["weight"] == pytest.approx(5000 / 5100)


def test_live_intraday_ledger_trades_pair_and_day_view(client):
    from horizon_trader import config
    from horizon_trader.datasources import massive

    data = config.data_dir()
    plan = {"ticker": "MIR", "side": -1, "level": 17.75, "stop_px": 18.82, "qty": 46}
    for name, entry, fee in (("orb", 17.70, 1.0), ("orb_alpaca_paper", 17.75, 0.0)):
        d = data / "live" / name
        (d / "days").mkdir(parents=True)
        pd.DataFrame({"date": ["2026-11-10", "2026-11-11"], "equity": [5000.0, 5020.0],
                      "cash": 5020.0}).to_csv(d / "equity.csv", index=False)  # fmt: skip
        pd.DataFrame({"time": ["2026-11-11 09:36:42", "2026-11-11 15:59:32"],
                      "strategy": name, "source": "x", "symbol": "MIR", "quantity": [-46, 46],
                      "price": [entry, 17.20], "ref_price": None, "open_price": None,
                      "commission": fee, "modeled_commission": 0.5,
                      "exec_id": ["a", "b"]}).to_csv(d / "fills.csv", index=False)  # fmt: skip
        (d / "days" / "2026-11-11.json").write_text(
            json.dumps(
                {"plan": plan, "candidates": [{"ticker": "MIR", "or_high": 18.4, "or_low": 17.75}]}
            )
        )
    out = client.get("/api/live/ledgers/orb").json()
    assert out["style"] == "intraday" and out["trade_stats"]["trades"] == 1
    t = dict(zip(out["trades"]["columns"], out["trades"]["rows"][0], strict=True))
    assert t["entry_slip_c"] == pytest.approx(5.0) and t["R"] == pytest.approx(0.50 / 1.07)
    p = dict(zip(out["pair_trades"]["columns"], out["pair_trades"]["rows"][0], strict=True))
    assert p["entry_diff_c"] == pytest.approx(-5.0)  # Alpaca sold 5c higher
    assert out["trading_days"] == ["2026-11-11"]

    path = massive.local_path("minute", pd.Timestamp("2026-11-11").date())
    path.parent.mkdir(parents=True)
    ts = pd.date_range("2026-11-11 09:30", periods=3, freq="1min", tz="America/New_York")
    pd.DataFrame({"ticker": ["MIR"] * 3, "ts": ts, "open": 18.0, "high": 18.1, "low": 17.9,
                  "close": 18.0, "volume": 1000.0}).to_parquet(path)  # fmt: skip
    day = client.get("/api/live/ledgers/orb/day", params={"date": "2026-11-11"}).json()
    assert day["symbol"] == "MIR" and len(day["candles"]) == 3
    assert day["plan"]["or_high"] == 18.4
    assert {f["broker"] for f in day["fills"]} == {"IBKR paper", "Alpaca paper"}
    wall = (pd.Timestamp("2026-11-11 09:30") - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")
    assert day["candles"][0]["t"] == wall  # 09:30 New York read as UTC wall time
    assert day["fills"][0]["t"] == wall + 6 * 60 + 42  # fills on the same clock
    assert client.get("/api/live/ledgers/orb/day", params={"date": "x"}).status_code == 400


def test_live_alpaca_follower_ledger_and_journal_health(client, tmp_path):
    import json

    from horizon_trader import config

    data = config.data_dir()
    d = data / "live" / "competition_ai_paper"
    d.mkdir(parents=True)
    pd.DataFrame({"date": ["2026-11-05"], "equity": [4_900.0], "cash": [3_900.0]}).to_csv(
        d / "equity.csv", index=False
    )
    (d / "state.json").write_text(
        json.dumps({"cash": 3_900.0, "holdings": {"SPY261218C00770000": 4}, "pending": []})
    )
    (d / "follow.json").write_text(json.dumps({"account": "PA9", "start": "2026-11-05", "records": {
        "2026-11-05-1": {"id": "2026-11-05-1", "date": "2026-11-05", "underlying": "SPY",
                         "structure": "long_call", "status": "open", "qty": 4, "cost": 840.0,
                         "quote_source": "ibkr", "reason": "", "confidence": 4}}}))  # fmt: skip
    (data / "journal" / "days" / "2026-11-04").mkdir(parents=True)  # started, no decision
    live = client.get("/api/live/summary").json()
    head = next(x for x in live["ledgers"] if x["name"] == "competition_ai_paper")
    assert head["kind"] == "paper" and head["account"] == "PA9"
    comp = client.get("/api/live/ledgers/competition_ai_paper").json()
    assert comp["positions"][0]["unit"] == "contracts" and comp["positions"][0]["last"] is None
    assert comp["totals"]["unpriced"] == ["SPY261218C00770000"]
    assert comp["ideas"]["total"] == 1 and "quote_source" in comp["ideas"]["columns"]
    journal = next(h for h in live["health"] if h["name"].startswith("Forecast journal"))
    assert journal["status"] == "bad"  # a day folder without decision.json = a failed run


def test_journal_day_serves_each_roles_exact_prompt(client, tmp_path):
    day = tmp_path / "data" / "journal" / "days" / "2026-11-24"
    (day / "reports").mkdir(parents=True)
    (day / "raw").mkdir()
    (day / "packet.md").write_text("# Market packet", encoding="utf-8")
    (day / "reports" / "news.md").write_text("news report", encoding="utf-8")
    (day / "raw" / "news.prompt.md").write_text("header + news role + packet", encoding="utf-8")
    (day / "raw" / "trader.prompt.md").write_text("trader prompt", encoding="utf-8")
    wrapper = {"reasoning_effort": "high", "web_searches": 16, "result": "news report"}
    rec = {"role": "news", "model": "gpt-6.1-sol", "tools": ["WebSearch"], "wrapper": wrapper}
    (day / "raw" / "news.json").write_text(json.dumps(rec), encoding="utf-8")
    got = client.get("/api/journal/2026-11-24").json()
    assert got["prompts"] == {"news": "header + news role + packet", "trader": "trader prompt"}
    assert got["meta"]["news"]["web_searches"] == 16 and got["meta"]["news"]["effort"] == "high"
    assert got["packet"] == "# Market packet" and got["reports"] == {"news": "news report"}


def test_journal_v2_serves_votes_reports_prompts_and_token_use(client, tmp_path):
    root = tmp_path / "data" / "journal" / "v2"
    day = root / "days" / "2026-11-25"
    (day / "reports").mkdir(parents=True)
    (day / "raw").mkdir()
    (root / "days" / "2026-11-30").mkdir()  # started, no vote yet
    (day / "packet.md").write_text("# Market packet", encoding="utf-8")
    (day / "tomorrow.md").write_text("# Tomorrow facts", encoding="utf-8")
    (day / "reports" / "news.md").write_text("news report", encoding="utf-8")
    (day / "raw" / "news.prompt.md").write_text("news prompt", encoding="utf-8")
    (day / "raw" / "forecaster_claude.prompt.md").write_text("forecaster prompt", "utf-8")
    codex_usage = {"input_tokens": 2_000_000, "cached_input_tokens": 1_900_000,
                   "output_tokens": 9000}  # fmt: skip
    news = {"model": "gpt-6.2-sol", "effort": "high", "web": True,
            "wrapper": {"usage": codex_usage, "web_searches": 40}}  # fmt: skip
    claude_usage = {"input_tokens": 18, "cache_read_input_tokens": 270_000,
                    "cache_creation_input_tokens": 64_000, "output_tokens": 34_000}  # fmt: skip
    wrapper = {"usage": claude_usage, "num_turns": 17, "total_cost_usd": 1.43}
    claude = {"model": "claude-opus-5-5", "effort": "max", "web": True, "wrapper": wrapper}
    (day / "raw" / "news.json").write_text(json.dumps(news), encoding="utf-8")
    (day / "raw" / "forecaster_claude.json").write_text(json.dumps(claude), encoding="utf-8")
    by_model = {"astra": {"direction": "up", "p_up": 52}, "claude": {"direction": "up", "p_up": 55}}
    vote = {"QQQ_1": {"direction": "up", "p_up": 53.5, "by_model": by_model}}
    rec = {"date": "2026-11-25", "decided_at": "2026-11-25T14:42:00-05:00", "prompt_sha": "abc",
           "analyst": ["gpt-6.2-sol", "high"], "forecasters": {}, "calls": {},
           "errors": {"analyst_earnings": "usage limit"}, "problems": {"astra": ["x"]},
           "vote": vote}  # fmt: skip
    (day / "vote.json").write_text(json.dumps(rec), encoding="utf-8")
    pd.DataFrame([{"date": "2026-11-25", "ticker": "QQQ", "horizon_days": 1, "source": "vote",
                   "model": "m", "direction": "up", "p_up": 53.5, "prompt_sha": "abc",
                   "exit_date": "", "ret": None, "hit": None}]).to_csv(
        root / "scored_forecasts.csv", index=False)  # fmt: skip
    live = tmp_path / "data" / "live" / "journal_tqqq_alpaca"
    live.mkdir(parents=True)
    (live / "equity.csv").write_text("date,equity,cash\n2026-11-25,5001.1,25.5\n", "utf-8")

    got = client.get("/api/journal_v2").json()
    assert [d["date"] for d in got["days"]] == ["2026-11-30", "2026-11-25"]
    assert got["days"][0]["complete"] is False
    assert got["days"][1]["vote"]["QQQ_1"]["p_up"] == 53.5
    assert got["days"][1]["errors"] == ["analyst_earnings"] and got["days"][1]["problems"] == ["x"]
    trades = {t["name"]: t for t in got["trades"]}
    assert trades["journal_tqqq_alpaca"]["equity"] == 5001.1
    assert trades["journal_qqq1dte_alpaca"]["equity"] is None
    assert got["forecasts"]["total"] == 1

    d = client.get("/api/journal_v2/2026-11-25").json()
    assert d["reports"] == {"news": "news report"} and d["tomorrow"] == "# Tomorrow facts"
    assert d["prompts"] == {"news": "news prompt", "forecaster_claude": "forecaster prompt"}
    n, c = d["meta"]["news"], d["meta"]["forecaster_claude"]
    assert n["input_tokens"] == 2_000_000 and n["cached_input_tokens"] == 1_900_000
    assert n["web_searches"] == 40 and n["effort"] == "high"
    assert c["input_tokens"] == 18 + 270_000 + 64_000 and c["cached_input_tokens"] == 270_000
    assert c["turns"] == 17 and c["cost_usd"] == 1.43
    assert client.get("/api/journal_v2/2026-01-01").status_code == 404


def test_spa_fallback_serves_index_for_client_routes(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    c = TestClient(server.create_app(static=dist))
    assert c.get("/research/orb_ema").text == "<html>app</html>"
    assert c.get("/api/does-not-exist").status_code == 404


def test_trade_bars_for_daily_trade(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    idx = pd.bdate_range("2024-01-01", periods=200)
    px = pd.Series(np.linspace(100, 120, 200), index=idx)
    (tmp_path / "bars").mkdir()
    pd.DataFrame({"open": px, "high": px + 1, "low": px - 1, "close": px}).to_parquet(
        tmp_path / "bars" / "SPY.parquet"
    )
    trade = pd.Series({"symbol": "SPY", "entry_time": idx[100], "exit_time": idx[110]})
    got = bars.trade_bars(trade, "daily")
    assert got.index[0] >= idx[100] - pd.Timedelta(days=40) and len(got) < 200


def test_live_check_runs_health_in_a_subprocess(client, monkeypatch):
    from types import SimpleNamespace

    from horizon_trader.dashboard.routes import live as L

    rows = [{"name": "IB Gateway", "status": "ok", "detail": "connected", "last": "2026-11-11"}]
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="noise\n" + json.dumps(rows), stderr="")

    monkeypatch.setattr(L.subprocess, "run", fake_run)
    out = client.get("/api/live/check").json()
    assert out["health"] == rows and out["checked_at"]
    assert calls[0][-3:] == ["-m", "horizon_trader.ops.health", "--json"]

    def broken(cmd, **kw):
        return SimpleNamespace(returncode=1, stdout="", stderr="Gateway down")

    monkeypatch.setattr(L.subprocess, "run", broken)
    r = client.get("/api/live/check")
    assert r.status_code == 502 and "Gateway down" in r.json()["detail"]


def test_option_fills_in_contracts_are_dollars_in_realized_and_round_trips(client):
    from horizon_trader import config

    d = config.data_dir() / "live" / "journal_qqq1dte_alpaca"
    d.mkdir(parents=True)
    pd.DataFrame({"date": ["2026-11-25", "2026-11-27"], "equity": [29_973.0, 30_018.0],
                  "cash": [28_013.0, 30_018.0]}).to_csv(d / "equity.csv", index=False)  # fmt: skip
    call = "QQQ261127C00614000"  # one contract bought at 19.87, sold at 20.05
    pd.DataFrame({"time": ["2026-11-25 15:15:12", "2026-11-27 12:15:20"], "strategy": d.name,
                  "source": "alpaca", "symbol": call, "quantity": [1.0, -1.0],
                  "price": [19.87, 20.05], "ref_price": None, "open_price": None,
                  "commission": 0.0, "modeled_commission": 0.0,
                  "exec_id": ["a", "b"]}).to_csv(d / "fills.csv", index=False)  # fmt: skip
    (d / "state.json").write_text(json.dumps({"cash": 30_018.0, "holdings": {}, "pending": []}))
    out = client.get(f"/api/live/ledgers/{d.name}").json()
    assert out["totals"]["realized"] == pytest.approx(18.0)
    assert out["totals"]["realized_pct"] == pytest.approx(18.0 / 1_987)  # on 100 x 19.87
    row = dict(zip(out["closed"]["columns"], out["closed"]["rows"][0], strict=True))
    assert row["qty"] == 1 and row["unit"] == "contracts" and row["exit"] == pytest.approx(20.05)
    assert row["cost"] == pytest.approx(1_987) and row["value"] == pytest.approx(2_005)
    assert row["realized_pct"] == pytest.approx(18.0 / 1_987)
    assert row["net_pct"] == row["realized_pct"] and row["days"] == 2  # $0 commission
    t = dict(zip(out["trades"]["columns"], out["trades"]["rows"][0], strict=True))
    assert t["qty"] == 1 and t["pnl"] == pytest.approx(18.0)
    assert out["trade_stats"]["net"] == pytest.approx(18.0)
