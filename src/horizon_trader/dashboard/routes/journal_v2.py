"""Journal v2 (agents/journal_v2.py): the two-model vote, each forecaster's cases, the analyst
reports, every exact prompt and each call's token use. Reads files only; scoring happens in the
job (`journal_v2.rescore`, one scorecard per test segment)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException

from horizon_trader import config
from horizon_trader.agents.journal_trader import LEDGERS, START_CASH
from horizon_trader.dashboard.serialize import clean, table

router = APIRouter(prefix="/api/journal_v2")
# analysts in pipeline order (recap only on 2026-11-25, merged into news by amendment 11)
ANALYSTS = ["market", "news", "earnings", "recap"]
FORECASTERS = ["forecaster_astra", "forecaster_claude"]
TRADE_LABELS = {"tqqq": "TQQQ long/short", "option": "QQQ next-expiry option"}


def _root() -> Path:
    return config.data_dir() / "journal" / "v2"


def _json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _days() -> list[dict]:
    out = []
    for d in sorted((_root() / "days").glob("????-??-??"), reverse=True):
        rec = _json(d / "vote.json")
        if rec is None:  # started but never voted: a failed or still-running day
            out.append({"date": d.name, "complete": False})
            continue
        out.append({
            "date": d.name, "complete": True, "prompt_sha": rec.get("prompt_sha"),
            "vote": rec.get("vote", {}), "errors": sorted(rec.get("errors") or {}),
            "problems": [p for ps in (rec.get("problems") or {}).values() for p in ps],
        })  # fmt: skip
    return out


def _trades() -> list[dict]:
    """The journal trade's two Alpaca paper ledgers (agents/journal_trader.py)."""
    out = []
    for key, name in LEDGERS.items():
        path = config.data_dir() / "live" / name / "equity.csv"
        eq = pd.read_csv(path) if path.exists() else pd.DataFrame()
        last = float(eq["equity"].iloc[-1]) if len(eq) else None
        out.append({
            "name": name, "label": TRADE_LABELS.get(key, key), "start": START_CASH[key],
            "equity": last, "date": str(eq["date"].iloc[-1]) if len(eq) else None,
            "days": int(len(eq)),
        })  # fmt: skip
    return out


def usage(raw: dict) -> dict:
    """Model, timing and token use of one call, from `codex exec` or `claude -p` records.
    Codex counts cached tokens inside input_tokens; Claude reports them separately."""
    w = raw.get("wrapper") or {}
    u = w.get("usage") or {}
    if "cached_input_tokens" in u:
        total_in, cached = u.get("input_tokens"), u.get("cached_input_tokens")
    elif u:
        cached = u.get("cache_read_input_tokens") or 0
        written = u.get("cache_creation_input_tokens") or 0
        total_in = (u.get("input_tokens") or 0) + cached + written
    else:
        total_in = cached = None
    return {
        "model": raw.get("model"), "effort": raw.get("effort"), "web": raw.get("web"),
        "started": raw.get("started"), "finished": raw.get("finished"),
        "input_tokens": total_in, "cached_input_tokens": cached,
        "output_tokens": u.get("output_tokens"), "web_searches": w.get("web_searches"),
        "turns": w.get("num_turns"), "cost_usd": w.get("total_cost_usd"),
    }  # fmt: skip


@router.get("")
def journal_v2() -> dict:
    root = _root()
    fc_path = root / "scored_forecasts.csv"
    forecasts = pd.read_csv(fc_path, dtype={"date": str}) if fc_path.exists() else pd.DataFrame()
    if len(forecasts):
        order = {"vote": 0, "astra": 1, "claude": 2}
        forecasts = forecasts.assign(_o=forecasts["source"].map(order)).sort_values(
            ["date", "ticker", "horizon_days", "_o"], ascending=[False, True, True, True]
        )
        forecasts = forecasts.drop(columns=["_o", "model"])
        for c in ("p_up", "ret", "hit"):
            forecasts[c] = pd.to_numeric(forecasts[c], errors="coerce")
    return clean({
        "exists": root.exists(),
        "summary": _json(root / "summary.json"),
        "days": _days(),
        "trades": _trades(),
        "forecasts": table(forecasts) if len(forecasts) else None,  # all rows: the page filters
    })  # fmt: skip


@router.get("/{day}")
def day(day: str) -> dict:
    folder = _root() / "days" / day
    if not day.replace("-", "").isdigit() or not folder.is_dir():
        raise HTTPException(404, f"no journal v2 day {day}")

    def text(path: Path) -> str | None:
        return path.read_text(encoding="utf-8") if path.exists() else None

    reports = {r: text(folder / "reports" / f"{r}.md") for r in ANALYSTS}
    prompts, meta = {}, {}
    for role in [*ANALYSTS, *FORECASTERS]:
        # the exact text the model received: header, role, packet, tomorrow facts, reports
        p = text(folder / "raw" / f"{role}.prompt.md")
        if p is not None:
            prompts[role] = p
        raw = _json(folder / "raw" / f"{role}.json")
        if raw:
            meta[role] = usage(raw)
    return clean({
        "date": day,
        "record": _json(folder / "vote.json"),
        "packet": text(folder / "packet.md"),
        "tomorrow": text(folder / "tomorrow.md"),
        "reports": {r: t for r, t in reports.items() if t is not None},
        "prompts": prompts,
        "meta": meta,
    })  # fmt: skip
