"""Prospective QQQ prior-session level study. Run on the mini with 'run', read with 'status'."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import asdict, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import mean

import numpy as np
import pandas as pd

from horizon_trader.config import data_dir, require_ops
from horizon_trader.datasources import massive, massive_ref
from horizon_trader.execution.costs import CostModel
from horizon_trader.intraday.features import session_open
from horizon_trader.intraday.market_momentum import PLANS
from horizon_trader.ops.jobs import NY, is_trading_day

FIRST_SESSION = date(2026, 11, 18)
MINUTE = pd.Timedelta(minutes=1)
MODELS = {
    "ibkr_tiered": replace(PLANS["tiered"], slippage_bps=1),
    "zero_commission": replace(PLANS["zero"], slippage_bps=1),
    "zero_worse_fill": replace(PLANS["zero"], slippage_bps=3),
}


def adjacent_session(day: date, step: int) -> date:
    day += timedelta(days=step)
    while not is_trading_day(day):
        day += timedelta(days=step)
    return day


def make_plan(day: date, daily: pd.DataFrame, splits: pd.DataFrame) -> dict:
    prior = adjacent_session(day, -1)
    history = daily.sort_index().tail(200)
    if len(history) != 200 or history.index[-1].date() != prior or not history.index.is_unique:
        raise ValueError(f"Need 200 distinct adjusted QQQ sessions ending {prior}")
    dates = list(history.index.date)
    if any(adjacent_session(b, -1) != a for a, b in zip(dates[:-1], dates[1:], strict=True)):
        raise ValueError("Gap in the QQQ daily history")
    prices = history[["high", "low", "close"]]
    if not np.isfinite(prices).all().all() or (prices <= 0).any().any():
        raise ValueError("Invalid QQQ daily price")
    prev, control = prices.iloc[-1], prices.iloc[-6]
    split_day = ((splits.ticker == "QQQ") & (splits.execution_date == pd.Timestamp(day))).any()
    sma = float(prices.close.mean())
    return {
        "session": day.isoformat(),
        "prior_session": prior.isoformat(),
        "prior_close": float(prev.close),
        "sma200": sma,
        "regime": "split_day" if split_day else "weak" if prev.close < sma else "above_or_at_sma",
        "control_source": history.index[-6].date().isoformat(),
        "levels": {
            "prior_low": float(prev.low),
            "prior_high": float(prev.high),
            "control_low": float(prev.close * control.low / control.close),
            "control_high": float(prev.close * control.high / control.close),
        },
        "budget": 2500,
        "models": {name: asdict(model) for name, model in MODELS.items()},
    }


def score(plan: dict, minute: pd.DataFrame) -> dict:
    """Minute timestamps label bar starts. Require uninterrupted coverage through the last exit."""
    if plan["regime"] != "weak":
        return {"status": plan["regime"], "trades": []}
    start = session_open(date.fromisoformat(plan["session"]))
    index = pd.date_range(start, periods=181, freq="min")  # 09:30 through 12:30 ET
    bars = minute.set_index("ts").sort_index().loc[index[0] : index[-1], ["open", "close"]]
    if not bars.index.equals(index) or not np.isfinite(bars).all().all() or (bars <= 0).any().any():
        raise ValueError(f"Incomplete or invalid QQQ minute data for {start.date()}")
    closes = bars.close.iloc[:150]  # last eligible signal bar begins at 11:59
    trades = []
    for label, level in plan["levels"].items():
        side = 1 if label.endswith("_low") else -1
        if side * (bars.open.iloc[0] - level) < 0:
            continue
        distances = side * (closes - level)
        breaches = distances[distances < 0]
        if breaches.empty:
            continue
        breach = breaches.index[0]
        reclaims = distances[(distances.index > breach) & (distances > 0)]
        if reclaims.empty:
            continue
        entry = reclaims.index[0] + MINUTE
        exit_at = entry + 30 * MINUTE
        px, end = float(bars.open[entry]), float(bars.open[exit_at])
        qty = int(plan["budget"] / px) * side
        if not qty:
            raise ValueError("QQQ price exceeds the frozen whole-share budget")
        gross = qty * (end - px)
        models = {}
        for name, settings in plan["models"].items():
            model = CostModel(**settings)
            buy_or_sell = model.fill_price(qty, px)
            cover_or_sell = model.fill_price(-qty, end)
            fees = model.total(qty, buy_or_sell) + model.total(-qty, cover_or_sell)
            net = qty * (cover_or_sell - buy_or_sell) - fees
            models[name] = {"fees": fees, "net_usd": net, "net_bps": net / abs(qty * px) * 1e4}
        trades.append(
            {
                "setup": label,
                "level": level,
                "breach_bar": breach.isoformat(),
                "signal_bar": reclaims.index[0].isoformat(),
                "entry_at": entry.isoformat(),
                "exit_at": exit_at.isoformat(),
                "entry_open": px,
                "exit_open": end,
                "shares_signed": qty,
                "gross_usd": gross,
                "gross_bps": gross / abs(qty * px) * 1e4,
                "models": models,
            }
        )
    return {"status": "scored" if trades else "no_signal", "trades": trades}


def db_path() -> Path:
    return data_dir() / "journal" / "qqq_levels" / "v1.sqlite"


def attach_quotes(day: date, trades: list[dict]) -> None:
    """Attach the last live two-sided quote observed by the mini by each reference time."""
    folder = data_dir() / "live" / "observations" / "quotes"
    files = [folder / f"{day}.parquet", *(folder / str(day)).glob("part-*.parquet")]
    columns = ["observed_utc", "bid", "ask", "market_data_type", "valid_two_sided"]
    frames = [
        pd.read_parquet(p, columns=columns, filters=[("symbol", "=", "QQQ")])
        for p in files
        if p.is_file()
    ]
    quotes = pd.concat(frames).set_index("observed_utc").sort_index() if frames else pd.DataFrame()
    for trade in trades:
        for leg in ["entry", "exit"]:
            at = pd.Timestamp(trade[f"{leg}_at"])
            evidence = None
            if not quotes.empty:
                idx = quotes.index.searchsorted(at, side="right") - 1
                if idx >= 0:
                    q = quotes.iloc[idx]
                    age = (at - q.name).total_seconds()
                    if (
                        age <= 2
                        and q.valid_two_sided
                        and q.market_data_type == 1
                        and 0 < q.bid <= q.ask
                        and np.isfinite(q.ask)
                    ):
                        evidence = {
                            "observed_at": q.name.isoformat(),
                            "age_seconds": age,
                            "bid": float(q.bid),
                            "ask": float(q.ask),
                        }
            trade[f"{leg}_quote"] = evidence


def local_plan(day: date) -> dict:
    daily = pd.read_parquet(data_dir() / "bars" / "QQQ.parquet", columns=["high", "low", "close"])
    return make_plan(day, daily, massive_ref.load_splits())


def collect(
    db: sqlite3.Connection,
    clock,
    planner=local_plan,
    loader=massive.load_day,
    quote_reader=attach_quotes,
) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS sessions (
        day TEXT PRIMARY KEY, frozen_at TEXT NOT NULL, plan TEXT NOT NULL,
        scored_at TEXT, outcome TEXT)""")
    now = clock()
    day = now.date()
    if now.time() >= time(16, 10) or not is_trading_day(day):
        day = adjacent_session(day, 1)
    opening = session_open(day)
    errors = []
    if (
        day >= FIRST_SESSION
        and not db.execute("SELECT 1 FROM sessions WHERE day=?", (day.isoformat(),)).fetchone()
    ):
        try:
            if now >= opening:
                raise ValueError("Missed pre-open plan")
            plan = planner(day)
            frozen = clock()
            if frozen >= opening:
                raise ValueError("Plan inputs arrived after the open")
            with db:
                db.execute(
                    "INSERT OR IGNORE INTO sessions(day,frozen_at,plan) VALUES(?,?,?)",
                    (day.isoformat(), frozen.isoformat(), json.dumps(plan, allow_nan=False)),
                )
        except (OSError, ValueError) as exc:
            errors.append(f"freeze {day}: {exc}")
    # Completed dates only. A data failure leaves that plan pending for the next run.
    for key, raw in db.execute(
        "SELECT day, plan FROM sessions WHERE outcome IS NULL AND day < ? ORDER BY day",
        (now.date().isoformat(),),
    ).fetchall():
        plan = json.loads(raw)
        try:
            minute = (
                loader(date.fromisoformat(key), "minute", ["QQQ"])
                if plan["regime"] == "weak"
                else pd.DataFrame()
            )
            outcome = score(plan, minute)
            if outcome["trades"]:
                quote_reader(date.fromisoformat(key), outcome["trades"])
            with db:
                db.execute(
                    "UPDATE sessions SET outcome=?, scored_at=? WHERE day=? AND outcome IS NULL",
                    (json.dumps(outcome, allow_nan=False), clock().isoformat(), key),
                )
        except (OSError, ValueError) as exc:
            errors.append(f"score {key}: {exc}")
    if errors:
        raise RuntimeError("\n".join(errors))


def status(db: sqlite3.Connection, today: date) -> None:
    sessions = db.execute("SELECT day, plan, outcome FROM sessions ORDER BY day").fetchall()
    print(f"QQQ levels v1 | first eligible session {FIRST_SESSION} | {len(sessions)} frozen")
    recorded = {key for key, _, _ in sessions}
    missed = [
        d.date().isoformat()
        for d in pd.date_range(FIRST_SESSION, today, inclusive="left")
        if d.date() < today and is_trading_day(d.date()) and d.date().isoformat() not in recorded
    ]
    if missed:
        print("Missed pre-open plans:", ", ".join(missed))
    counts = Counter()
    samples = defaultdict(list)
    for key, plan_json, result in sessions:
        if result is None:
            counts["pending"] += 1
            plan = json.loads(plan_json)
            print(
                f"{key} pending | {plan['regime']} | prior low {plan['levels']['prior_low']:.2f}"
                f" | prior high {plan['levels']['prior_high']:.2f}"
            )
            continue
        outcome = json.loads(result)
        counts[outcome["status"]] += 1
        for trade in outcome["trades"]:
            samples[trade["setup"]].append(trade)
    print("Session outcomes:", dict(counts))
    for label, trades in sorted(samples.items()):
        gross = mean(t["gross_bps"] for t in trades)
        print(f"{label} | {len(trades)} signals | mean gross {gross:+.2f} bps")
        for model in trades[0]["models"]:
            values = [t["models"][model] for t in trades]
            print(
                f"  {model}: mean {mean(v['net_bps'] for v in values):+.2f} bps, "
                f"total ${sum(v['net_usd'] for v in values):+.2f}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "status"])
    args = parser.parse_args()
    path = db_path()
    if args.command == "run":
        require_ops("write QQQ forward observations")
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            collect(db, lambda: datetime.now(NY))
    if path.exists():
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
            status(db, datetime.now(NY).date())
    else:
        print(f"No plans frozen. First eligible session {FIRST_SESSION}.")


if __name__ == "__main__":
    main()
