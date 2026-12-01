"""Data shaping for the Live pages, from the files each forward test keeps under data/live/<name>/.

    equity.csv   date, equity, cash (one row per run date)
    fills.csv    execution.ledger.FILL_COLUMNS
    state.json   cash, holdings, pending
    marks.json   the prices the last equity row was marked at (Ledger.record_equity); the pages
                 lay live prices on top (dashboard.live_quotes, overlay_marks)
    splits.json  splits applied to holdings (momentum book): "SNDK 2026-11-20 x8"
    days/<date>.json   ORB runners: scanner, candidates, plan (trigger level, stop)
    checks.jsonl       QQQ noise runner: bands and signal at each check time

Pure functions over those files, so the API and the tests can't disagree. Nothing here
places an order or calls a broker.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.backtest import analytics as A
from horizon_trader.execution.ledger import is_option, multiplier

# What each forward test is, how to show it and what to compare it with. Unknown ledgers fall
# back to `meta()`'s guesses, so a new forward test shows up without editing this.
STRATEGIES: dict[str, dict] = {
    "daily_book_shadow": {
        "label": "ETF daily book", "broker": "Simulator", "style": "position",
        "benchmarks": ["SPY"], "pair": "daily_book_alpaca_paper",
        "about": "Momentum, vol-managed SPY, trend and RSI(2) sleeves; MOO orders filled at the "
                 "next open by the cost model.",
    },
    "daily_book_alpaca_paper": {
        "label": "ETF daily book", "broker": "Alpaca paper", "style": "position",
        "benchmarks": ["SPY"], "pair": "daily_book_shadow",
        "about": "Same targets as the shadow ledger, fractional Alpaca paper orders at the open.",
    },
    "momentum_top10_alpaca_paper": {
        "label": "Large-cap momentum top 10", "broker": "Alpaca paper", "style": "position",
        "benchmarks": ["SPY", "QQQ"],
        "about": "12-1 momentum, top 10 of the point-in-time 200 largest, monthly; orders queue "
                 "pre-market for the open.",
    },
    "competition_ai_paper": {
        "label": "AI contest trader", "broker": "Alpaca paper", "style": "position",
        "benchmarks": ["SPY"],
        "about": "GPT-6 Astra researches and decides at 13:30; code sizes and checks every order.",
    },
    "orb": {
        "label": "ORB top-1", "broker": "IBKR paper", "style": "intraday", "benchmarks": [],
        "pair": "orb_alpaca_paper",
        "about": "5-minute opening-range breakout on the top Stocks in Play pick, 1-ATR stop, "
                 "out at the close.",
    },
    "orb_alpaca_paper": {
        "label": "ORB top-1", "broker": "Alpaca paper", "style": "intraday", "benchmarks": [],
        "pair": "orb",
        "about": "The IBKR runner's pick traded on Alpaca at $0 commission, to compare mechanics.",
    },
    "journal_tqqq_alpaca": {
        "label": "Journal v2 vote: TQQQ", "broker": "Alpaca paper", "style": "position",
        "benchmarks": ["QQQ"],
        "about": "TQQQ long or short $5k close to close on the QQQ 1-day call when gpt-6.2-astra "
                 "and Claude Opus agree; flat otherwise.",
    },
    "journal_qqq1dte_alpaca": {
        "label": "Journal v2 vote: QQQ 1DTE", "broker": "Alpaca paper", "style": "position",
        "benchmarks": ["QQQ"],
        "about": "One QQQ next-day option ~1 sd in the money on the v2 vote, sold at the next "
                 "run (never held into expiry).",
    },
    "treasury_calendar_shadow": {
        "label": "Treasury calendar (IEF windows)", "broker": "Simulator", "style": "position",
        "benchmarks": ["IEF"],
        "about": "Forward test frozen 2026-11-24: 1x IEF over each month's last 2 sessions and "
                 "the 3 sessions around FOMC decisions, bought and sold at the close; rebuilt "
                 "nightly from official closes (research/diversifiers/treasury_forward).",
    },
    "qqq_noise_alpaca_paper": {
        "label": "QQQ noise area", "broker": "Alpaca paper", "style": "intraday",
        "benchmarks": ["QQQ"],
        "about": "Intraday momentum outside the noise area (Zarattini, Aziz & Barbon 2024), "
                 "checks every 30 minutes, flat at the close.",
    },
}  # fmt: skip

SPLIT = re.compile(r"^(?P<ticker>\S+) (?P<date>\d{4}-\d{2}-\d{2}) x(?P<ratio>[\d.eE+-]+)$")


def meta(name: str) -> dict:
    known = STRATEGIES.get(name, {})
    broker = (
        "Alpaca paper" if "alpaca" in name
        else "Simulator" if name.endswith("_shadow")
        else "IBKR paper"
    )  # fmt: skip
    out = {
        "label": name.replace("_", " "), "broker": broker, "style": "position",
        "benchmarks": ["SPY"], "pair": None, "about": "",
    } | known  # fmt: skip
    out["kind"] = (
        "shadow" if name.endswith("_shadow") else "paper" if name.endswith("_paper") else "live"
    )
    return out


# ---------------------------------------------------------------- files


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except (OSError, ValueError):
        return None


def read_equity(folder: Path) -> pd.DataFrame:
    eq = pd.read_csv(folder / "equity.csv", parse_dates=["date"]).set_index("date").sort_index()
    return eq[~eq.index.duplicated(keep="last")]


def read_fills(folder: Path) -> pd.DataFrame:
    path = folder / "fills.csv"
    if not path.exists():
        return pd.DataFrame(columns=["time", "symbol", "quantity", "price", "commission"])
    f = pd.read_csv(path)
    f["time"] = pd.to_datetime(f["time"], format="mixed")
    for col in ("quantity", "price", "ref_price", "open_price", "commission",
                "modeled_commission"):  # fmt: skip
        if col in f:
            f[col] = pd.to_numeric(f[col], errors="coerce")
    return f.sort_values("time", kind="stable", ignore_index=True)


def read_plans(folder: Path) -> dict[str, dict]:
    """days/<date>.json of an ORB runner -> {date: day record}."""
    out = {}
    for path in sorted((folder / "days").glob("????-??-??.json")):
        record = read_json(path)
        if record is not None:
            out[path.stem] = record
    return out


def read_checks(folder: Path) -> pd.DataFrame:
    """checks.jsonl of the QQQ noise runner (one row per check)."""
    path = folder / "checks.jsonl"
    if not path.exists():
        return pd.DataFrame()
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("kind") == "check":
            rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert("America/New_York")
    return df


def splits_applied(folder: Path) -> list[tuple[str, pd.Timestamp, float]]:
    """(ticker, execution date, new shares per old share) from splits.json."""
    out = []
    for entry in (read_json(folder / "splits.json") or {}).get("applied", []):
        m = SPLIT.match(str(entry))
        if m:
            out.append((m["ticker"], pd.Timestamp(m["date"]), float(m["ratio"])))
    return out


# ---------------------------------------------------------------- positions


def adjust_for_splits(fills: pd.DataFrame, splits) -> pd.DataFrame:
    """Restate fills before each split in post-split shares (quantity x ratio, price / ratio),
    so they add up to the split-adjusted holdings in state.json."""
    f = fills.copy()
    for ticker, day, ratio in splits:
        before = (f["symbol"] == ticker) & (f["time"] < day)
        f.loc[before, "quantity"] *= ratio
        f.loc[before, "price"] /= ratio
    return f


def cost_basis(fills: pd.DataFrame) -> pd.DataFrame:
    """Average-cost bookkeeping per symbol, as brokers show it: adding to a position moves the
    average, reducing it realizes (price - average) and leaves the average alone, and crossing
    zero restarts the average at the fill price. Prices exclude commissions.

    Returns symbol -> qty, avg_cost (per share; per-share premium for options), realized
    (dollars, option multiplier applied), closed_cost (dollars: average cost of every share
    closed, so realized_pct = realized / closed_cost is the dollar-weighted return of the closed
    part, short sales included), commissions, opened (time the current position started),
    fills."""
    rows = {}
    for symbol, g in fills.groupby("symbol", sort=False):
        pos = avg = realized = closed_cost = fees = 0.0
        opened = None
        mult = multiplier(symbol)
        for f in g.itertuples():
            q, px = float(f.quantity), float(f.price)
            fees += float(getattr(f, "commission", 0.0) or 0.0)
            if abs(pos) < 1e-9 or np.sign(q) == np.sign(pos):
                if abs(pos) < 1e-9:
                    opened = f.time
                avg = (pos * avg + q * px) / (pos + q)
                pos += q
                continue
            closing = min(abs(q), abs(pos))
            realized += np.sign(pos) * closing * (px - avg) * mult
            closed_cost += closing * avg * mult
            new = pos + q
            if abs(new) < 1e-9:
                pos, avg, opened = 0.0, 0.0, None
            elif np.sign(new) != np.sign(pos):  # flipped: the rest opens at this fill
                pos, avg, opened = new, px, f.time
            else:
                pos = new
        rows[symbol] = {
            "qty": pos if abs(pos) > 1e-9 else 0.0,
            "avg_cost": avg if abs(pos) > 1e-9 else None,
            "realized": realized,
            "closed_cost": closed_cost,
            "realized_pct": realized / closed_cost if closed_cost > 0 else None,
            "commissions": fees,
            "opened": opened,
            "fills": len(g),
        }
    cols = ["qty", "avg_cost", "realized", "closed_cost", "realized_pct", "commissions", "opened",
            "fills"]  # fmt: skip
    return pd.DataFrame.from_dict(rows, orient="index", columns=cols)


CLOSED_COLUMNS = ["symbol", "unit", "qty", "avg_cost", "exit", "value", "cost", "realized",
                  "realized_pct", "commissions", "net_pct", "opened", "closed", "days",
                  "fills"]  # fmt: skip


def _fee(f) -> float:
    fee = float(getattr(f, "commission", 0.0) or 0.0)
    return fee if np.isfinite(fee) else 0.0


def closed_positions(fills: pd.DataFrame) -> pd.DataFrame:
    """One row per position that went from flat back to flat, laid out like `positions`: qty
    (signed shares or contracts opened), avg_cost and exit (volume-weighted entry and exit fill
    prices, per share; per-share premium for options), value (qty x exit, what it was closed
    for), cost (qty x avg_cost), realized = value - cost (before commissions; equal to the
    average-cost P&L of cost_basis, since every share opened was closed), realized_pct (of
    |cost|), commissions, net_pct (after them), opened, closed, days, fills. A fill that crosses
    zero closes the position and opens the next at its price; its commission is split by
    quantity. Positions still open are not here (their partial sells count in cost_basis)."""
    rows = []
    for symbol, g in fills.groupby("symbol", sort=False):
        mult = multiplier(symbol)
        pos, cur = 0.0, None
        for f in g.itertuples():
            q, px, fee = float(f.quantity), float(f.price), _fee(f)
            if abs(pos) < 1e-9 or np.sign(q) == np.sign(pos):  # opening or adding
                cur = cur or {"side": np.sign(q), "qty": 0.0, "paid": 0.0, "got": 0.0,
                              "fees": 0.0, "opened": f.time, "fills": 0}  # fmt: skip
                cur["qty"] += abs(q)
                cur["paid"] += abs(q) * px
                cur["fees"] += fee
                cur["fills"] += 1
                pos += q
                continue
            closing = min(abs(q), abs(pos))
            cur["got"] += closing * px
            cur["fees"] += fee * closing / abs(q)
            cur["fills"] += 1
            new = pos + q
            if abs(new) < 1e-9 or np.sign(new) != np.sign(pos):
                avg, exit_ = cur["paid"] / cur["qty"], cur["got"] / cur["qty"]
                qty = cur["side"] * cur["qty"]
                cost, value = qty * avg * mult, qty * exit_ * mult
                realized = value - cost
                rows.append({
                    "symbol": symbol, "unit": "contracts" if mult != 1 else "shares",
                    "qty": qty, "avg_cost": avg, "exit": exit_, "value": value, "cost": cost,
                    "realized": realized, "realized_pct": realized / abs(cost) if cost else None,
                    "commissions": cur["fees"],
                    "net_pct": (realized - cur["fees"]) / abs(cost) if cost else None,
                    "opened": cur["opened"], "closed": f.time,
                    "days": (f.time.normalize() - cur["opened"].normalize()).days,
                    "fills": cur["fills"],
                })  # fmt: skip
                cur = None
                if abs(new) >= 1e-9:  # flipped: the rest opens the next position at this fill
                    cur = {"side": np.sign(new), "qty": abs(new), "paid": abs(new) * px,
                           "got": 0.0, "fees": fee * abs(new) / abs(q), "opened": f.time,
                           "fills": 1}  # fmt: skip
            pos = new
    out = pd.DataFrame(rows, columns=CLOSED_COLUMNS)
    return out.sort_values("closed", ascending=False, ignore_index=True) if len(out) else out


def last_bar_close(data: Path, symbol: str) -> tuple[float, str] | None:
    path = data / "bars" / f"{symbol}.parquet"
    if not path.exists():
        return None
    try:
        close = pd.read_parquet(path, columns=["close"])["close"].dropna()
    except (OSError, KeyError, ValueError):
        return None
    if close.empty:
        return None
    return float(close.iloc[-1]), pd.Timestamp(close.index[-1]).strftime("%Y-%m-%d")


def massive_closes(data: Path, symbols: list[str]) -> dict[str, tuple[float, str]]:
    """Official closes from the newest Massive daily file (unadjusted: the price that traded)."""
    files = sorted((data / "massive" / "day").glob("*/????-??-??.parquet"))
    if not files or not symbols:
        return {}
    try:
        df = pd.read_parquet(files[-1], columns=["ticker", "close"],
                             filters=[("ticker", "in", list(symbols))])  # fmt: skip
    except (OSError, ValueError):
        return {}
    return {str(r.ticker): (float(r.close), files[-1].stem) for r in df.itertuples()}


def resolve_marks(folder: Path, symbols: list[str], data: Path) -> dict[str, dict]:
    """A price for each symbol, best source first: marks.json (the prices the ledger's last
    equity row used, so positions add up to equity), the daily bar cache, the newest Massive
    daily file. Options without a ledger mark stay unpriced."""
    marks: dict[str, dict] = {}
    saved = read_json(folder / "marks.json") or {}
    for s in symbols:
        px = (saved.get("prices") or {}).get(s)
        if px is not None and np.isfinite(px):
            marks[s] = {"price": float(px), "date": saved.get("date"), "source": "ledger"}
    for s in symbols:
        if s in marks or is_option(s):
            continue
        got = last_bar_close(data, s)
        if got:
            marks[s] = {"price": got[0], "date": got[1], "source": "bar cache"}
    missing = [s for s in symbols if s not in marks and not is_option(s)]
    for s, (px, day) in massive_closes(data, missing).items():
        marks[s] = {"price": px, "date": day, "source": "Massive close"}
    return marks


def overlay_marks(marks: dict[str, dict], live: dict[str, dict] | None,
                  symbols: list[str]) -> dict[str, dict]:  # fmt: skip
    """`marks` with live prices (dashboard.live_quotes) on top for `symbols`: a live price
    replaces a mark from the same day or earlier, never a newer one."""
    out = dict(marks)
    for s in symbols:
        new = (live or {}).get(s)
        old = out.get(s)
        if new and (old is None or not old.get("date") or new["date"] >= str(old["date"])):
            out[s] = new
    return out


def live_equity(cash: float, holdings: dict[str, float], marks: dict[str, dict]) -> float | None:
    """Booked cash plus every holding at its mark (option multiplier applied), the way the
    ledgers compute equity; None if any holding has no price."""
    total = float(cash)
    for symbol, qty in holdings.items():
        mark = marks.get(symbol)
        if mark is None:
            return None
        total += float(qty) * mark["price"] * multiplier(symbol)
    return total


def positions(holdings: dict[str, float], basis: pd.DataFrame, marks: dict[str, dict],
              equity: float | None) -> list[dict]:  # fmt: skip
    """One row per held symbol: quantity (from state.json, the source of truth), average cost
    and opening time (from fills), last price, value, unrealized P&L and weight."""
    rows = []
    for symbol, qty in holdings.items():
        qty = float(qty)
        mult = multiplier(symbol)
        b = basis.loc[symbol] if symbol in basis.index else None
        avg = b["avg_cost"] if b is not None else None
        avg = None if avg is None or pd.isna(avg) else float(avg)
        mark = marks.get(symbol)
        last = mark["price"] if mark else None
        value = qty * last * mult if last is not None else None
        cost = qty * avg * mult if avg is not None else None
        unreal = value - cost if value is not None and cost is not None else None
        fills_qty = float(b["qty"]) if b is not None else 0.0
        rows.append({
            "symbol": symbol,
            "unit": "contracts" if mult != 1 else "shares",
            "qty": qty,
            "avg_cost": avg,
            "last": last,
            "mark_date": mark["date"] if mark else None,
            "mark_source": mark["source"] if mark else None,
            "mark_time": mark.get("time") if mark else None,
            "mark_live": bool(mark.get("live")) if mark else False,
            "value": value,
            "cost": cost,
            "unrealized": unreal,
            "unrealized_pct": unreal / abs(cost) if unreal is not None and cost else None,
            "weight": value / equity if value is not None and equity else None,
            "opened": b["opened"].isoformat() if b is not None and pd.notna(b["opened"]) else None,
            "reconciled": abs(fills_qty - qty) < 1e-6 * max(1.0, abs(qty)),
        })  # fmt: skip
    rows.sort(key=lambda r: -abs(r["value"] or 0))
    return rows


# ---------------------------------------------------------------- intraday trades


def orb_entry_refs(fills: pd.DataFrame, plans: dict[str, dict]) -> pd.Series:
    """The ORB trigger level for each entry fill (a fill on the plan's date, ticker and side);
    IBKR fills carry no ref_price, so slippage is measured against the plan."""
    ref = pd.Series(np.nan, index=fills.index)
    for i, f in fills.iterrows():
        plan = (plans.get(f["time"].strftime("%Y-%m-%d")) or {}).get("plan") or {}
        if (plan.get("ticker") == f["symbol"] and plan.get("level") is not None
                and np.sign(f["quantity"]) == np.sign(plan.get("side", 0))):  # fmt: skip
            ref[i] = float(plan["level"])
    return ref


def fill_slippage(fills: pd.DataFrame, plans: dict[str, dict]) -> pd.DataFrame:
    """Adds `ref`, the price execution is judged against, and `slip_c`: cents per share paid
    versus it, positive = worse (bought above / sold below). At-the-open orders are judged
    against the day's open (their ref_price is the previous close they were sized on, so the
    gap would swamp execution); others against ref_price (the signal), else the ORB trigger."""
    f = fills.copy()
    nan = pd.Series(np.nan, index=f.index)
    ref = f["open_price"] if "open_price" in f else nan
    ref = ref.fillna(f["ref_price"]) if "ref_price" in f else ref
    f["ref"] = ref.fillna(orb_entry_refs(f, plans)) if plans else ref
    f["slip_c"] = np.sign(f["quantity"]) * (f["price"] - f["ref"]) * 100
    return f


def trades(fills: pd.DataFrame, plans: dict[str, dict] | None = None) -> pd.DataFrame:
    """Round trips (FIFO) with the ORB plan joined on the entry date: trigger level, stop,
    R multiple, slippage at entry and exit, and whether the trade was held overnight."""
    cols = ["entry_time", "exit_time", "symbol", "side", "qty", "entry_px", "exit_px",
            "entry_slip_c", "exit_slip_c", "level", "stop_px", "R", "bps", "gross", "costs",
            "pnl", "overnight"]  # fmt: skip
    if fills.empty:
        return pd.DataFrame(columns=cols)
    plans = plans or {}
    f = fill_slippage(fills, plans)
    rt = A.round_trips(f.rename(columns={"time": "date"}))
    if rt.empty:
        return pd.DataFrame(columns=cols)
    # fills hold option contracts at the per-share premium: dollars need the 100x
    rt["gross"] = rt["gross"] * rt["symbol"].map(multiplier)
    rt["pnl"] = rt["gross"] - rt["costs"]
    slip = f.groupby(["symbol", "time"])["slip_c"].first()
    rt["entry_slip_c"] = [
        slip.get((s, t)) for s, t in zip(rt["symbol"], rt["entry_time"], strict=True)
    ]
    rt["exit_slip_c"] = [
        slip.get((s, t)) for s, t in zip(rt["symbol"], rt["exit_time"], strict=True)
    ]
    level, stop = [], []
    for s, t in zip(rt["symbol"], rt["entry_time"], strict=True):
        plan = (plans.get(t.strftime("%Y-%m-%d")) or {}).get("plan") or {}
        ok = plan.get("ticker") == s
        level.append(plan.get("level") if ok else None)
        stop.append(plan.get("stop_px") if ok else None)
    rt["level"] = pd.to_numeric(pd.Series(level, index=rt.index), errors="coerce")
    rt["stop_px"] = pd.to_numeric(pd.Series(stop, index=rt.index), errors="coerce")
    risk = (rt["level"] - rt["stop_px"]).abs()
    rt["R"] = rt["side"] * (rt["exit_px"] - rt["entry_px"]) / risk.where(risk > 0)
    rt["bps"] = rt["side"] * (rt["exit_px"] / rt["entry_px"] - 1) * 1e4
    rt["overnight"] = rt["entry_time"].dt.date != rt["exit_time"].dt.date
    return rt[cols].sort_values("entry_time", ascending=False, ignore_index=True)


def pair_trades(mine: pd.DataFrame, other: pd.DataFrame) -> pd.DataFrame:
    """The same pick traded on two brokers, side by side (matched on entry date and symbol).
    `*_diff` = other minus mine: positive entry_diff_c means the other broker filled worse."""
    cols = ["date", "symbol", "side", "entry", "other_entry", "entry_diff_c", "exit",
            "other_exit", "pnl", "other_pnl", "pnl_diff"]  # fmt: skip
    if mine.empty and other.empty:
        return pd.DataFrame(columns=cols)

    def keyed(t: pd.DataFrame) -> pd.DataFrame:
        if t.empty:
            empty = pd.MultiIndex.from_arrays([[], []], names=["date", "symbol"])
            return pd.DataFrame(columns=["side", "entry", "exit", "pnl"], index=empty, dtype=float)
        t = t.copy()
        t["date"] = pd.to_datetime(t["entry_time"]).dt.strftime("%Y-%m-%d")
        return t.groupby(["date", "symbol"]).agg(
            side=("side", "first"), entry=("entry_px", "mean"), exit=("exit_px", "mean"),
            pnl=("pnl", "sum"),
        )  # fmt: skip

    a, b = keyed(mine), keyed(other)
    m = a.join(b.add_prefix("other_"), how="outer").reset_index()
    m["side"] = m["side"].fillna(m["other_side"])
    m["entry_diff_c"] = m["side"] * (m["other_entry"] - m["entry"]) * 100
    m["pnl_diff"] = m["other_pnl"] - m["pnl"]
    return m[cols].sort_values("date", ascending=False, ignore_index=True)


def pair_fills(mine: pd.DataFrame, other: pd.DataFrame) -> pd.DataFrame:
    """The same order filled two ways (e.g. the shadow cost model vs Alpaca paper), matched on
    date, symbol and direction; quantities are summed and prices volume-weighted. `diff_bps`
    = how much worse (+) the other ledger's fill was, in basis points of this one's price."""
    cols = ["date", "symbol", "side", "qty", "price", "other_qty", "other_price", "diff_bps"]
    if mine.empty or other.empty:
        return pd.DataFrame(columns=cols)

    def keyed(f: pd.DataFrame) -> pd.DataFrame:
        f = f.assign(date=f["time"].dt.strftime("%Y-%m-%d"), side=np.sign(f["quantity"]),
                     notional=f["quantity"] * f["price"])  # fmt: skip
        g = f.groupby(["date", "symbol", "side"])[["quantity", "notional"]].sum()
        return pd.DataFrame({"qty": g["quantity"], "price": g["notional"] / g["quantity"]})

    m = keyed(mine).join(keyed(other).add_prefix("other_"), how="inner").reset_index()
    m["diff_bps"] = m["side"] * (m["other_price"] / m["price"] - 1) * 1e4
    return m[cols].sort_values(["date", "symbol"], ascending=[False, True], ignore_index=True)


def daily_pnl(equity: pd.Series) -> pd.Series:
    """Dollar change of equity per run date (the first row is the starting balance)."""
    return equity.diff().iloc[1:]


# ---------------------------------------------------------------- day view


def trading_days(folder: Path, fills: pd.DataFrame) -> list[str]:
    days = {t.strftime("%Y-%m-%d") for t in fills["time"]} if len(fills) else set()
    days |= {p.stem for p in (folder / "days").glob("????-??-??.json")}
    checks = read_checks(folder)
    if len(checks):
        days |= set(checks["time"].dt.strftime("%Y-%m-%d"))
    return sorted(days, reverse=True)


def day_plan(plans: dict[str, dict], day: str) -> dict | None:
    """The ORB plan for `day` plus its candidate row (opening-range high and low)."""
    record = plans.get(day) or {}
    plan = record.get("plan")
    if not plan:
        return None
    cand = next((c for c in record.get("candidates") or [] if c.get("ticker") == plan["ticker"]),
                {})  # fmt: skip
    return {
        **plan,
        "or_high": cand.get("or_high"),
        "or_low": cand.get("or_low"),
        "decision": record.get("decision"),
    }


def day_symbols(fills: pd.DataFrame, plan: dict | None, checks: pd.DataFrame, day: str,
                default: str | None = None) -> list[str]:  # fmt: skip
    """Symbols worth charting on `day`: what was traded, the ORB pick, the noise ticker."""
    syms = []
    if plan and plan.get("ticker"):
        syms.append(plan["ticker"])
    if len(fills):
        on_day = fills[fills["time"].dt.strftime("%Y-%m-%d") == day]
        syms += [s for s in on_day["symbol"].unique() if not is_option(s)]
    if len(checks) and default:
        syms.append(default)
    return list(dict.fromkeys(syms))
