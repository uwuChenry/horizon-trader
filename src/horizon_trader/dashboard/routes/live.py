"""Forward tests and paper accounts: ledgers under data/live, IBKR observations, job health.

    /api/live/summary            every ledger's headline + job health (sidebar, Overview, Live)
    /api/live/ledgers/{name}     one ledger: equity vs benchmarks, open positions with cost
                                 basis, closed positions, round trips, the paired broker's
                                 trades, fills
    /api/live/ledgers/{name}/day one session: minute bars, fills, ORB levels / noise bands
    /api/live/check              every health check now, with a live IB Gateway connection

Read-only: nothing here places an order. `/check` opens one read-only IB Gateway connection
(in a subprocess running `ops.health --json`) to test it live. The summary and ledger pages mark
holdings at live Alpaca prices (dashboard.live_quotes, fetched when a page asks, reused 60 s).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from horizon_trader import config
from horizon_trader.backtest import analytics as A
from horizon_trader.dashboard import live_quotes
from horizon_trader.dashboard import live_view as V
from horizon_trader.dashboard.serialize import clean, points, seconds, table
from horizon_trader.ops.health import health, observations

router = APIRouter(prefix="/api/live")
NOISE_TICKER = "QQQ"
IDEA_COLS = ["id", "date", "underlying", "structure", "confidence", "status", "qty", "limit",
             "cost", "quote_source", "reason", "close_reason"]  # fmt: skip
FILL_COLS = ["time", "symbol", "quantity", "price", "ref", "slip_c", "ref_price", "open_price",
             "commission", "modeled_commission", "source"]  # fmt: skip


def live_root() -> Path:
    return config.data_dir() / "live"


def folder_for(name: str) -> Path:
    folder = live_root() / name
    if "/" in name or "\\" in name or name.startswith(".") or not (folder / "equity.csv").exists():
        raise HTTPException(404, f"No ledger {name}")
    return folder


def bar_close(symbol: str) -> pd.Series | None:
    path = config.data_dir() / "bars" / f"{symbol}.parquet"
    if not path.exists():
        return None
    close = pd.read_parquet(path, columns=["close"])["close"]
    close.index = pd.DatetimeIndex(close.index).tz_localize(None).normalize()
    return close


def benchmark(symbol: str, index: pd.DatetimeIndex, start_equity: float) -> pd.Series | None:
    close = bar_close(symbol)
    if close is None or not len(index):
        return None
    b = close.reindex(index).ffill().dropna()
    return b / b.iloc[0] * start_equity if len(b) else None


def quote_symbols(folder: Path) -> list[str]:
    """What the live view of a ledger needs priced: its holdings and benchmarks."""
    state = V.read_json(folder / "state.json") or {}
    return [*(state.get("holdings") or {}), *V.meta(folder.name)["benchmarks"]]


def live_now(folder: Path, state: dict, eq: pd.Series, live: dict | None,
             bench_starts: dict[str, float]) -> dict | None:  # fmt: skip
    """The ledger now: booked cash and holdings (state.json) with live prices laid over its own
    marks. Fills since the ledger's last run aren't booked yet, so they aren't in it (the IBKR
    ORB ledger books the day's trade at 18:00; the Alpaca intraday runners as they fill)."""
    cash = state.get("cash")
    if live is None or cash is None or not len(eq):
        return None
    holdings = {s: q for s, q in (state.get("holdings") or {}).items() if q}
    marks = V.overlay_marks(V.resolve_marks(folder, list(holdings), config.data_dir()), live,
                            list(holdings))  # fmt: skip
    equity = V.live_equity(cash, holdings, marks)
    if equity is None:
        return None
    used = [marks[s] for s in holdings if marks[s].get("live")]
    booked, start = float(eq.iloc[-1]), float(eq.iloc[0])
    benches = [
        {"symbol": s, "return": live[s]["price"] / b0 - 1}
        for s, b0 in bench_starts.items() if s in live and b0
    ]  # fmt: skip
    return {
        "equity": equity,
        "change": equity - booked,
        "change_pct": equity / booked - 1 if booked else None,
        "return": equity / start - 1 if start else None,
        "since": eq.index[-1].strftime("%Y-%m-%d"),
        "asof": max((m["time"] for m in used), default=None),
        "sources": sorted({m["source"] for m in used}),
        "live_symbols": len(used),
        "symbols": len(holdings),
        "benchmarks": benches,
    }


def headline(folder: Path, live: dict | None = None) -> dict:
    """The numbers a forward test is judged on, cheap enough for every page load. `live`
    (dashboard.live_quotes.marks) adds `live`: the same numbers at today's prices."""
    m = V.meta(folder.name)
    eq = V.read_equity(folder)["equity"]
    state = V.read_json(folder / "state.json") or {}
    holdings = state.get("holdings") or {}
    stats = A.equity_stats(eq) if len(eq) > 2 else {}
    start = float(eq.iloc[0]) if len(eq) else None
    benches, bench_starts = [], {}
    for sym in m["benchmarks"]:
        close = bar_close(sym) if start else None
        if close is None:
            continue
        b = close.reindex(pd.DatetimeIndex(eq.index)).ffill().dropna()
        if len(b):
            benches.append({"symbol": sym, "return": float(b.iloc[-1] / b.iloc[0] - 1)})
            bench_starts[sym] = float(b.iloc[0])
    out = {
        "name": folder.name,
        **{k: m[k] for k in ("label", "broker", "style", "kind", "about", "pair")},
        "start": eq.index[0].strftime("%Y-%m-%d") if len(eq) else None,
        "end": eq.index[-1].strftime("%Y-%m-%d") if len(eq) else None,
        "days": int(len(eq)),
        "start_equity": start,
        "equity_now": float(eq.iloc[-1]) if len(eq) else None,
        "return": float(eq.iloc[-1] / eq.iloc[0] - 1) if len(eq) else None,
        "day_pnl": float(eq.iloc[-1] - eq.iloc[-2]) if len(eq) > 1 else None,
        "day_return": float(eq.iloc[-1] / eq.iloc[-2] - 1) if len(eq) > 1 else None,
        "max_dd": stats.get("max DD"),
        "cash": state.get("cash"),
        "open_positions": len(holdings),
        "pending": len(state.get("pending") or []),
        "equity": points(eq),
        "benchmarks": benches,
        "live": live_now(folder, state, eq, live, bench_starts),
    }
    for pin in ("follow.json", "alpaca_account.json", "trader.json"):  # Alpaca account pins
        account = (V.read_json(folder / pin) or {}).get("account")
        if account:
            out["account"] = account
            break
    return out


def ledger_detail(folder: Path) -> dict:
    live = live_quotes.marks(quote_symbols(folder))
    out = headline(folder, live)
    eq = V.read_equity(folder)["equity"]
    state = V.read_json(folder / "state.json") or {}
    holdings = state.get("holdings") or {}
    data = config.data_dir()
    fills = V.read_fills(folder)
    plans = V.read_plans(folder)
    adjusted = V.adjust_for_splits(fills, V.splits_applied(folder))
    basis = V.cost_basis(adjusted)
    marks = V.overlay_marks(V.resolve_marks(folder, list(holdings), data), live, list(holdings))
    now = out["live"]["equity"] if out["live"] else out["equity_now"]
    pos = V.positions(holdings, basis, marks, now)
    trades = V.trades(fills, plans)
    out["benchmarks"] = [
        b | {"points": points(benchmark(b["symbol"], pd.DatetimeIndex(eq.index), eq.iloc[0]))}
        for b in out["benchmarks"]
    ]
    out["daily_pnl"] = points(V.daily_pnl(eq))
    out["drawdown"] = points(A.drawdown(eq)) if len(eq) > 1 else []
    out["positions"] = pos
    out["pending"] = state.get("pending", [])
    closed = V.closed_positions(adjusted)
    out["closed"] = table(closed) if len(closed) else None
    unreal = [p["unrealized"] for p in pos if p["unrealized"] is not None]
    closed_cost = float(basis["closed_cost"].sum()) if len(basis) else 0.0
    out["totals"] = {
        "realized": float(basis["realized"].sum()) if len(basis) else 0.0,
        "realized_pct": float(basis["realized"].sum()) / closed_cost if closed_cost > 0 else None,
        "unrealized": float(sum(unreal)) if unreal else None,
        "invested": float(sum(p["value"] for p in pos if p["value"] is not None)),
        "unpriced": [p["symbol"] for p in pos if p["last"] is None],
    }
    out["trades"] = table(trades) if len(trades) else None
    if len(trades):
        wins = trades["pnl"] > 0
        out["trade_stats"] = {
            "trades": int(len(trades)),
            "win_rate": float(wins.mean()),
            "net": float(trades["pnl"].sum()),
            "avg": float(trades["pnl"].mean()),
            "avg_R": float(trades["R"].mean()) if trades["R"].notna().any() else None,
            "avg_entry_slip_c": float(trades["entry_slip_c"].mean())
            if trades["entry_slip_c"].notna().any()
            else None,
            "overnight": int(trades["overnight"].sum()),
        }
    out["pair_trades"] = out["pair_fills"] = None
    pair = out.get("pair")
    if pair and (live_root() / pair / "equity.csv").exists():
        other_folder = live_root() / pair
        other_fills = V.read_fills(other_folder)
        if out["style"] == "intraday":  # same pick, two brokers: compare whole trades
            other = V.trades(other_fills, V.read_plans(other_folder))
            paired = V.pair_trades(trades, other)
            out["pair_trades"] = table(paired) if len(paired) else None
        else:  # same targets, two fill models: compare each order's fill price
            paired = V.pair_fills(fills, other_fills)
            out["pair_fills"] = table(paired) if len(paired) else None
        out["pair_label"] = f"{V.meta(pair)['label']} ({V.meta(pair)['broker']})"
    out["fills"] = None
    out["commissions"] = None
    if len(fills):
        f = V.fill_slippage(fills, plans).iloc[::-1].head(300)
        out["fills"] = table(f[[c for c in FILL_COLS if c in f]])
        out["commissions"] = {
            "actual": float(pd.to_numeric(fills["commission"], errors="coerce").sum()),
            "modeled": float(
                pd.to_numeric(fills.get("modeled_commission"), errors="coerce").sum()
            ),  # fmt: skip
            "orders": int(len(fills)),
        }
    if (folder / "follow.json").exists():  # the retired journal follower's idea log
        records = (V.read_json(folder / "follow.json") or {}).get("records") or {}
        ideas = pd.DataFrame(
            [{c: r.get(c) for c in IDEA_COLS} for r in records.values()], columns=IDEA_COLS
        )
        out["ideas"] = table(ideas.sort_values("id", ascending=False)) if len(ideas) else None
    out["trading_days"] = V.trading_days(folder, fills) if out["style"] == "intraday" else []
    return out


def ledger_or_error(folder: Path, build) -> dict:
    try:
        return build(folder)
    except (OSError, ValueError, KeyError) as exc:
        return {"name": folder.name, "label": folder.name, "error": str(exc)}


@router.get("/summary")
def summary() -> dict:
    root = live_root()
    folders = sorted(p.parent for p in root.glob("*/equity.csv"))
    live = live_quotes.marks([s for f in folders for s in quote_symbols(f)])  # one fetch for all
    ledgers = [ledger_or_error(f, lambda f: headline(f, live)) for f in folders]
    return clean(
        {
            "ledgers": ledgers,
            "health": health(),
            "observations": observations(),
            "kill_switch": (root / "KILL").exists(),
        }
    )


@router.get("")
def live() -> dict:
    """Kept for old bookmarks and scripts: the summary."""
    return summary()


@router.get("/ledgers/{name}")
def ledger(name: str) -> dict:
    folder = folder_for(name)
    out = ledger_or_error(folder, ledger_detail)
    if "error" in out:
        raise HTTPException(500, f"{name}: {out['error']}")
    return clean(out)


def minute_candles(day: str, symbol: str) -> list[dict]:
    from horizon_trader.datasources import massive
    from horizon_trader.intraday import features as F

    d = pd.Timestamp(day).date()
    path = massive.local_path("minute", d)
    if not path.exists():
        return []
    start = F.session_open(d)
    window = [("ticker", "==", symbol), ("ts", ">=", start),
              ("ts", "<", start + pd.Timedelta(hours=6.5))]  # fmt: skip
    b = pd.read_parquet(path, filters=window).sort_values("ts")
    return [
        {"t": s, "o": o, "h": h, "l": lo, "c": c, "v": v}
        for s, o, h, lo, c, v in zip(
            seconds(b["ts"]), b["open"], b["high"], b["low"], b["close"], b["volume"], strict=True
        )  # fmt: skip
    ]


@router.get("/ledgers/{name}/day")
def day_view(name: str, date: str, symbol: str | None = Query(None)) -> dict:
    """One session of an intraday forward test: Massive minute bars (they arrive with the next
    morning's download), this ledger's fills and the paired broker's, the ORB plan's levels,
    the noise runner's bands at each check."""
    folder = folder_for(name)
    try:
        pd.Timestamp(date)
    except ValueError as exc:
        raise HTTPException(400, f"bad date {date}") from exc
    m = V.meta(name)
    fills = V.read_fills(folder)
    plan = V.day_plan(V.read_plans(folder), date)
    checks = V.read_checks(folder)
    on_day = checks[checks["time"].dt.strftime("%Y-%m-%d") == date] if len(checks) else checks
    default = NOISE_TICKER if len(on_day) else None
    symbols = V.day_symbols(fills, plan, on_day, date, default)
    symbol = symbol or (symbols[0] if symbols else None)

    def marks_for(f: pd.DataFrame, broker: str) -> list[dict]:
        if f.empty or symbol is None:
            return []
        f = f[(f["time"].dt.strftime("%Y-%m-%d") == date) & (f["symbol"] == symbol)]
        ts = f["time"].dt.tz_localize("America/New_York")
        return [
            {"t": s, "qty": float(q), "price": float(p), "broker": broker}
            for s, q, p in zip(seconds(ts), f["quantity"], f["price"], strict=True)
        ]

    fills_out = marks_for(fills, m["broker"])
    pair = m.get("pair")
    if pair and (live_root() / pair / "equity.csv").exists():
        fills_out += marks_for(V.read_fills(live_root() / pair), V.meta(pair)["broker"])
    bands = []
    if len(on_day) and symbol == NOISE_TICKER:
        ts = seconds(on_day["time"])
        for col in ("price", "upper", "lower", "vwap"):
            if col in on_day:
                vals = pd.to_numeric(on_day[col], errors="coerce")
                bands.append({"name": col, "points": [
                    {"t": t, "v": float(v)} for t, v in zip(ts, vals, strict=True) if np.isfinite(v)
                ]})  # fmt: skip
    checks_out = None
    if len(on_day):
        keep = [c for c in ("time", "price", "upper", "lower", "vwap", "target", "position", "qty",
                            "source") if c in on_day]  # fmt: skip
        checks_out = table(on_day[keep].assign(time=on_day["time"].dt.strftime("%H:%M")))
    return clean(
        {
            "date": date,
            "symbol": symbol,
            "symbols": symbols,
            "candles": minute_candles(date, symbol) if symbol else [],
            "fills": fills_out,
            "plan": plan if plan and plan.get("ticker") == symbol else None,
            "bands": bands,
            "checks": checks_out,
        }
    )


CHECK_TIMEOUT = 120  # seconds; the Gateway connect alone times out after 10


def run_check(run=None) -> list[dict]:
    """The 18:30 health job's checks, with a live IB Gateway connection, in a fresh process:
    ib_async needs its own event loop, and a subprocess always runs the code on disk."""
    run = run or subprocess.run  # looked up at call time (tests patch it)
    proc = run(
        [sys.executable, "-m", "horizon_trader.ops.health", "--json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=CHECK_TIMEOUT, check=False,
    )  # fmt: skip
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("[")]
    if proc.returncode or not lines:
        raise RuntimeError((proc.stderr or proc.stdout or f"exit {proc.returncode}")[-500:])
    return json.loads(lines[-1])


@router.get("/check")
def check() -> dict:
    """Run every health check now, including a live (read-only) IB Gateway connection."""
    try:
        rows = run_check()
    except (RuntimeError, subprocess.TimeoutExpired, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"health check failed: {exc}") from exc
    return clean({"health": rows, "checked_at": datetime.now().astimezone().isoformat()})
