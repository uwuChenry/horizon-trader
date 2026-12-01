"""Forecast journal v2: two frontier models vote on tomorrow. FORWARD TEST ONLY, no orders.

    uv run python -m horizon_trader.agents.journal_v2 run      # 14:30 ET weekdays
    uv run python -m horizon_trader.agents.journal_v2 score    # rescore only (evening)
    uv run python -m horizon_trader.agents.journal_v2 report   # print the scorecard

Pipeline (research/journal_v2/protocol.md), all saved under data/journal/v2/days/<date>/ before
any outcome exists; a day is never rebuilt:
  v1's market packet + code-computed tomorrow facts (agents/tomorrow.py)
  -> analysts, once, on gpt-6.2-sol at high effort: news (incl. the last sessions' closing-bell
     story, only what the packet lacks) and earnings (web search), market (no tools)
  -> two independent forecasters, both with web search to check the research and the latest
     news: gpt-6.2-astra (xhigh, `codex exec`) and Claude Opus 5.5 (max, `claude -p`); each writes
     a bull and a bear case, then p_up and a direction for SPY and QQQ at 1, 5 and 20 days
  -> vote (code): a call only where both agree, else "none" (abstain); p_up = their mean.
The journal-trade forward test (agents/journal_trader.py) trades the vote's QQQ 1-day call.
v1 (agents/journal.py) keeps running unchanged as the baseline.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from horizon_trader import config
from horizon_trader.agents import book, tomorrow
from horizon_trader.agents import prompts_v2 as P
from horizon_trader.llm.codex import codex, is_codex_model

NY = ZoneInfo("America/New_York")
# Sol at high (protocol amendment 10): on 2026-11-25 the three Astra web analysts read 2.1-2.7M
# tokens each, ~83% of v2's ChatGPT usage, and v1 then hit the plan's limit at 15:00. Sol costs
# a quarter of Astra per token. Astra forecasts at xhigh: Artificial Analysis scores its xhigh
# equal to max (62) at ~63% of the cost and about half the time. Claude stays at max (own quota).
ANALYST = ("gpt-6.2-sol", "high")
# source -> (model, reasoning effort, web search)
FORECASTERS = {
    "astra": ("gpt-6.2-astra", "xhigh", True),
    "claude": ("claude-opus-5-5", "max", True),
}
TIMEOUT = 1500  # seconds per call; the trade at 15:15 uses the vote only if it exists by then
QUOTES_CLIENT_ID = 38  # IBKR read-only quotes for the packet (v1 uses 31)

# runner(prompt, model, effort, web, schema) -> wrapper dict with `result` (+ structured_output)
Runner = Callable[[str, str, str, bool, dict | None], dict]


def root() -> Path:
    return config.data_dir() / "journal" / "v2"


def claude_cmd(model: str, effort: str, web: bool, schema: dict | None) -> list[str]:
    tools = ["WebSearch", "WebFetch"] if web else []
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--output-format", "json",
           "--strict-mcp-config", "--no-session-persistence",
           "--tools", ",".join(tools)]  # fmt: skip
    if tools:
        cmd += ["--allowedTools", ",".join(tools)]
    if schema is not None:
        cmd += ["--json-schema", json.dumps(schema)]
    return cmd


def claude(prompt: str, model: str, effort: str, web: bool, schema: dict | None) -> dict:
    with tempfile.TemporaryDirectory(prefix="ht-claude-") as tmp:
        proc = subprocess.run(
            claude_cmd(model, effort, web, schema), input=prompt, capture_output=True, text=True,
            encoding="utf-8", timeout=TIMEOUT, check=False, cwd=tmp,
        )  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError(f"claude -p exit {proc.returncode}: {proc.stderr[:300]}")
    wrapper = json.loads(proc.stdout)
    if wrapper.get("is_error"):
        raise RuntimeError(f"claude -p failed: {str(wrapper.get('result'))[:300]}")
    return wrapper | {"backend": "claude -p", "reasoning_effort": effort}


def default_runner(prompt: str, model: str, effort: str, web: bool, schema: dict | None) -> dict:
    if is_codex_model(model):
        return codex(prompt, model, web=web, schema=schema, effort=effort, timeout=TIMEOUT)
    return claude(prompt, model, effort, web, schema)


def answer(wrapper: dict, structured: bool):
    if structured:
        return wrapper.get("structured_output") or json.loads(wrapper["result"])
    return str(wrapper.get("result", "")).strip()


def _section(title: str, body: str) -> str:
    return f"\n\n---\n\n## {title}\n\n{body.strip()}\n"


class Day:
    def __init__(self, today: str):
        self.today = today
        self.dir = root() / "days" / today
        (self.dir / "reports").mkdir(parents=True, exist_ok=True)
        (self.dir / "raw").mkdir(exist_ok=True)

    def call(self, role: str, prompt: str, model: str, effort: str, web: bool, runner: Runner,
             schema: dict | None = None):  # fmt: skip
        """One role, once; a finished text role is read back instead of re-asked."""
        report = self.dir / "reports" / f"{role}.md"
        if schema is None and report.exists():
            return report.read_text(encoding="utf-8")
        (self.dir / "raw" / f"{role}.prompt.md").write_text(prompt, encoding="utf-8")
        started = datetime.now(NY).isoformat(timespec="seconds")
        wrapper = runner(prompt, model, effort, web, schema)
        finished = datetime.now(NY).isoformat(timespec="seconds")
        rec = {"role": role, "model": model, "effort": effort, "web": web, "started": started,
               "finished": finished, "wrapper": wrapper}  # fmt: skip
        (self.dir / "raw" / f"{role}.json").write_text(json.dumps(rec, indent=1), "utf-8")
        out = answer(wrapper, schema is not None)
        if schema is None:
            report.write_text(out + "\n", encoding="utf-8")
        return out


# ---------------------------------------------------------------- tomorrow facts


def yahoo_minute_bars(symbol: str, today: str) -> pd.DataFrame:
    """Today's regular-session 1-minute bars from Yahoo (near real time during the session)."""
    import yfinance as yf

    h = yf.Ticker(symbol).history(period="1d", interval="1m", auto_adjust=False, prepost=False)
    if h.empty:
        return pd.DataFrame()
    h.index = h.index.tz_convert(NY)
    h = h[h.index.strftime("%Y-%m-%d") == today]
    h = h.between_time("09:30", "15:59")
    return h.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]


def tomorrow_text(market, today: str, bars=yahoo_minute_bars, daily=None) -> tuple[str, dict]:
    from horizon_trader.diversifiers.treasury_calendar import fomc_dates
    from horizon_trader.ops.jobs import EARLY_CLOSES, NYSE_HOLIDAYS

    d = date.fromisoformat(today)
    fomc = [x.date() for x in fomc_dates()["date"]]
    cal = tomorrow.calendar_facts(d, NYSE_HOLIDAYS, EARLY_CLOSES, fomc)
    if daily is None:
        from horizon_trader.datasources.store import load_bars

        daily = load_bars(["SPY", "QQQ", "^VIX"])["close"]
    hist = daily[daily.index < pd.Timestamp(today)]
    intraday, rates = {}, {}
    vix_now = None
    try:
        vix = market.closes(
            ["^VIX"], (pd.Timestamp(today) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
        )
        vix_now = float(vix.iloc[-1, 0])
    except Exception:  # noqa: BLE001 - context only
        pass
    for sym in ("SPY", "QQQ"):
        prev = float(hist[sym].dropna().iloc[-1])
        try:
            intraday[sym] = tomorrow.intraday_facts(bars(sym, today), prev)
        except Exception:  # noqa: BLE001 - context only
            intraday[sym] = None
        today_pct = intraday[sym]["today_pct"] if intraday[sym] else None
        rates[sym] = tomorrow.base_rates(hist[sym], hist["^VIX"], fomc, today_pct=today_pct,
                                         vix_now=vix_now, cal=cal)  # fmt: skip
    nums = {"calendar": cal, "intraday": intraday, "vix_now": vix_now,
            "base_rates": {s: t.to_dict("records") for s, t in rates.items()}}  # fmt: skip
    return tomorrow.render(cal, intraday, rates), nums


# ---------------------------------------------------------------- vote and records


def validate(decision: dict) -> list[str]:
    problems = []
    have = {(f["ticker"], f["horizon_days"]): f for f in decision.get("forecasts", [])}
    for key in P.MANDATORY:
        f = have.get(key)
        if f is None:
            problems.append(f"missing {key[0]} {key[1]}d")
        elif (f["p_up"] > 50 and f["direction"] == "down") or (
            f["p_up"] < 50 and f["direction"] == "up"
        ):
            problems.append(f"{key[0]} {key[1]}d: direction {f['direction']} vs p_up {f['p_up']}")
    return problems


def vote(calls: dict[str, dict | None]) -> dict[tuple[str, int], dict]:
    """Per mandatory call: both models agree -> that direction, else 'none'. p_up = mean."""
    out = {}
    for key in P.MANDATORY:
        got = {}
        for src, dec in calls.items():
            if dec is None:
                continue
            for f in dec.get("forecasts", []):
                if (f["ticker"], f["horizon_days"]) == key:
                    got[src] = f
        dirs = {f["direction"] for f in got.values()}
        both = len(got) == len(calls)
        out[key] = {
            "direction": dirs.pop() if both and len(dirs) == 1 else "none",
            "p_up": float(np.mean([f["p_up"] for f in got.values()])) if both else None,
            "by_model": {s: {"direction": f["direction"], "p_up": f["p_up"]}
                         for s, f in got.items()},
        }  # fmt: skip
    return out


def forecast_rows(today: str, calls: dict, votes: dict) -> list[dict]:
    sha, rows = P.prompt_sha(), []
    for (t, h), v in votes.items():
        for src, f in v["by_model"].items():
            rows.append({"date": today, "ticker": t, "horizon_days": h, "source": src,
                         "model": FORECASTERS[src][0], "direction": f["direction"],
                         "p_up": f["p_up"], "prompt_sha": sha})  # fmt: skip
        rows.append({"date": today, "ticker": t, "horizon_days": h, "source": "vote",
                     "model": "+".join(f[0] for f in FORECASTERS.values()),
                     "direction": v["direction"], "p_up": v["p_up"],
                     "prompt_sha": sha})  # fmt: skip
    return rows


def append_rows(rows: list[dict]) -> None:
    path = root() / "forecasts.csv"
    new = pd.DataFrame(rows)
    if path.exists():
        old = pd.read_csv(path, dtype={"date": str})
        new = pd.concat([old, new]).drop_duplicates(
            ["date", "ticker", "horizon_days", "source"], keep="first"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(path, index=False)


def run(today: str, market, runner: Runner = default_runner, bars=yahoo_minute_bars,
        daily=None) -> dict:  # fmt: skip
    from horizon_trader.agents.market import packet

    day = Day(today)
    if (day.dir / "vote.json").exists():
        raise SystemExit(f"{today} already has a v2 vote; days are never rebuilt")
    now = datetime.now(NY).strftime("%H:%M")
    head = P.COMMON.format(today=today, now=now)
    if (day.dir / "packet.md").exists():
        pkt = (day.dir / "packet.md").read_text(encoding="utf-8")
        tom = (day.dir / "tomorrow.md").read_text(encoding="utf-8")
    else:
        pkt, nums = packet(market, today)
        tom, facts = tomorrow_text(market, today, bars=bars, daily=daily)
        (day.dir / "packet.md").write_text(pkt, encoding="utf-8")
        (day.dir / "packet.json").write_text(json.dumps(nums, indent=1, default=float), "utf-8")
        (day.dir / "tomorrow.md").write_text(tom, encoding="utf-8")
        (day.dir / "tomorrow.json").write_text(json.dumps(facts, indent=1, default=str), "utf-8")
    inputs = _section("Market packet", pkt) + _section("Tomorrow facts", tom)
    web = P.WEB_RULES.format(now=now)
    model, effort = ANALYST
    jobs = {"market": (P.ANALYSTS["market"] + inputs, False),
            "news": (P.ANALYSTS["news"] + web + inputs, True),
            "earnings": (P.ANALYSTS["earnings"] + web + inputs, True)}  # fmt: skip
    errors: dict[str, str] = {}
    reports: dict[str, str] = {}
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {r: ex.submit(day.call, r, head + p, model, effort, w, runner)
                for r, (p, w) in jobs.items()}  # fmt: skip
        for r, f in futs.items():
            try:
                reports[r] = f.result()
            except Exception as exc:  # noqa: BLE001 - a lost report must not lose the day
                errors[f"analyst_{r}"] = repr(exc)[:500]
                reports[r] = f"(This report is missing: the analyst call failed: {exc})"
    titles = {
        "market": "Market analyst",
        "news": "News analyst",
        "earnings": "Earnings analyst",
    }
    evidence = inputs + "".join(_section(titles[r], reports[r]) for r in jobs)

    calls: dict[str, dict | None] = {}

    def forecast(src: str):
        m, e, w = FORECASTERS[src]
        prompt = head + P.FORECASTER.format(now=now) + evidence  # its own web rules inside
        return day.call(f"forecaster_{src}", prompt, m, e, w, runner, P.SCHEMA)

    with ThreadPoolExecutor(len(FORECASTERS)) as ex:
        futs = {s: ex.submit(forecast, s) for s in FORECASTERS}
        for s, f in futs.items():
            try:
                calls[s] = f.result()
            except Exception as exc:  # noqa: BLE001 - one model failing means no vote, not no record
                calls[s], errors[s] = None, repr(exc)[:500]
    problems = {s: validate(d) for s, d in calls.items() if d is not None}
    votes = vote(calls)
    append_rows(forecast_rows(today, calls, votes))
    record = {
        "date": today, "decided_at": datetime.now(NY).isoformat(timespec="seconds"),
        "prompt_sha": P.prompt_sha(), "analyst": ANALYST, "forecasters": FORECASTERS,
        "calls": calls, "errors": errors, "problems": problems,
        "vote": {f"{t}_{h}": v for (t, h), v in votes.items()},
    }  # fmt: skip
    (day.dir / "vote.json").write_text(json.dumps(record, indent=1, default=float), "utf-8")
    rescore(market)
    return record


def read_vote(today: str) -> dict | None:
    path = root() / "days" / today / "vote.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------------------------------------------------------------- scoring


def rescore(market) -> dict:
    """Hit rate, Brier score and coverage per source and horizon, with baselines on the same
    forecasts: always-up, always-down, yesterday's direction, and v1's call where it exists."""
    path = root() / "forecasts.csv"
    if not path.exists():
        return {}
    fc = pd.read_csv(path, dtype={"date": str})
    start = (pd.Timestamp(fc["date"].min()) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
    closes = market.closes(["SPY", "QQQ"], start)
    called = fc[fc["direction"].isin(["up", "down"])].assign(benchmark="")
    scored = book.score_forecasts(called, closes) if len(called) else called
    allrows = fc.merge(scored[["date", "ticker", "horizon_days", "source", "exit_date", "ret",
                               "hit"]], how="left", on=["date", "ticker", "horizon_days",
                                                        "source"])  # fmt: skip
    allrows.to_csv(root() / "scored_forecasts.csv", index=False)
    v1 = config.data_dir() / "journal" / "scored_forecasts.csv"
    v1df = pd.read_csv(v1, dtype={"date": str}) if v1.exists() else pd.DataFrame()
    out = []
    # one test segment per prompt_sha (protocol: a prompt or model change starts a new one)
    first = allrows.groupby("prompt_sha")["date"].min()
    for (seg, src, h), g in allrows.groupby(["prompt_sha", "source", "horizon_days"]):
        done = g[g["ret"].notna()]
        rec = {"segment": seg, "segment_start": first[seg], "source": src, "horizon": int(h),
               "days": int(g["date"].nunique()),
               "calls": int(len(g[g["direction"] != "none"])),
               "scored": int(len(done))}  # fmt: skip
        if len(done):
            up = (done["ret"] > 0).astype(float)
            p = done["p_up"] / 100
            rec |= {"hit_rate": float(done["hit"].mean()), "always_up": float(up.mean()),
                    "always_down": float(1 - up.mean()),
                    "brier": float(((p - up) ** 2).mean()) if p.notna().all() else None,
                    "brier_always_54": float(((0.54 - up) ** 2).mean())}  # fmt: skip
            if h == 1:
                prev = _yesterday_direction(done, closes)
                rec["yesterday_direction"] = float(prev.mean()) if len(prev) else None
            if len(v1df):
                m = done.merge(v1df[v1df["horizon_days"] == h][["date", "ticker", "hit"]],
                               on=["date", "ticker"], suffixes=("", "_v1"))  # fmt: skip
                rec["v1_same_calls"] = float(m["hit_v1"].mean()) if len(m) else None
        out.append(rec)
    out.sort(key=lambda r: (r["segment_start"], r["source"], r["horizon"]))
    summ = {"updated": datetime.now(NY).isoformat(timespec="seconds"), "rows": out}
    (root() / "summary.json").write_text(json.dumps(summ, indent=1, default=float), "utf-8")
    return summ


def _yesterday_direction(done: pd.DataFrame, closes: pd.DataFrame) -> pd.Series:
    """Hit of 'same direction as today's move' on the same 1-day forecasts."""
    hits = []
    for r in done.itertuples(index=False):
        s = closes[r.ticker].dropna()
        d = pd.Timestamp(r.date)
        if d not in s.index or s.index.get_loc(d) == 0:
            continue
        today_up = s.loc[d] > s.iloc[s.index.get_loc(d) - 1]
        hits.append(float(today_up == (r.ret > 0)))
    return pd.Series(hits, dtype=float)


def report() -> None:
    path = root() / "summary.json"
    if not path.exists():
        print("no journal v2 yet")
        return
    s = json.loads(path.read_text(encoding="utf-8"))
    print(f"Journal v2, updated {s['updated']}")
    segment = None
    for r in s["rows"]:
        if r.get("segment") != segment:
            segment = r.get("segment")
            print(f" segment {segment} (from {r.get('segment_start')})")
        if not r.get("scored"):
            print(f"  {r['source']:<6} {r['horizon']:>2}d: {r['calls']} calls, none scored yet")
            continue
        brier = r.get("brier")
        b = f", Brier {brier:.3f} (always 54%: {r['brier_always_54']:.3f})" if brier else ""
        base = f"always-up {r['always_up']:.0%}, always-down {r['always_down']:.0%}"
        print(f"  {r['source']:<6} {r['horizon']:>2}d: hit {r['hit_rate']:.0%} on "
              f"{r['scored']} ({base}){b}")  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("command", choices=["run", "score", "report"])
    p.add_argument("--no-ibkr", action="store_true", help="Yahoo's delayed quotes only")
    a = p.parse_args()
    if a.command == "report":
        report()
        return
    config.require_ops(f"journal v2 {a.command}")
    from horizon_trader.agents.market import YahooMarket, is_weekday

    today = datetime.now(NY).strftime("%Y-%m-%d")
    if not is_weekday(today):
        raise SystemExit(f"{today} is a weekend")
    from horizon_trader.datasources.ibkr_quotes import IBKRQuotes

    market = YahooMarket(quotes=None if a.no_ibkr else IBKRQuotes(client_id=QUOTES_CLIENT_ID))
    if a.command == "score":
        rescore(market)
    else:
        rec = run(today, market)
        for key, v in rec["vote"].items():
            models = ", ".join(
                f"{s} {m['direction']} {m['p_up']}%" for s, m in v["by_model"].items()
            )
            print(f"  {key}: decision {v['direction']} ({models})")
        for s, err in rec["errors"].items():
            print(f"  ERROR {s}: {err}")
    report()


if __name__ == "__main__":
    main()
