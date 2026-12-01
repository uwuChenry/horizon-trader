"""Journal trade: ALPACA PAPER forward test of journal v2's QQQ 1-day vote (no live switch).

    uv run python -m horizon_trader.agents.journal_trader run [--exit-only]   # 15:15 ET weekdays
    uv run python -m horizon_trader.agents.journal_trader status

Two Alpaca paper accounts, one per strategy, each with its own virtual ledger (data/live/<name>/,
the format of execution/ledger.py), so their buying power, margin and positions never mix. The
option ledger starts at $30k: one contract a day at 55% accuracy had a 95th-percentile one-year
drawdown of ~$28k (research/short_dte_spreads, account size); the TQQQ ledger at $5k:
  ALPACA_JOURNAL_TQQQ_API_KEY / _SECRET_KEY      -> journal_tqqq_alpaca
  ALPACA_JOURNAL_OPTIONS_API_KEY / _SECRET_KEY   -> journal_qqq1dte_alpaca (options level 2+)
  journal_tqqq_alpaca      TQQQ long or short $5k (ledger equity) on the vote, flat on "none";
                           held close to close, so a repeated call keeps the position
  journal_qqq1dte_alpaca   one QQQ option on the next expiry, ~1 sd in the money (sd from the
                           live ATM straddle), bought now and sold at the next run (it is then
                           0DTE: never held into expiry)
Each run, in order: book unbooked fills, reconcile each account's positions with its ledger
(stop on any gap), quote yesterday's control contracts, sell held options, buy today's, move
TQQQ to its target. Option orders are limits from the mid toward the far side, then a market
order as the last resort for an exit. Controls (always-up, always-down, opposite side) come from
the call and put quoted every day, traded or not (research/journal_v2/protocol.md).
Kill switch (data/live/KILL) or a 13:00 early close: exits only, nothing new (on early closes the
12:15 early_exit job runs it, 45 minutes before the close like 15:15 on a normal day).
Timing: 15:15, before Alpaca's expiration-day auto-liquidation (15:45 ET for broad ETFs like
QQQ, 15:30 for stocks) of ITM options in accounts that can't afford exercise (~$65k for one
QQQ contract), which could cancel our working sell and leave the ledger out of step.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from horizon_trader import config
from horizon_trader.execution.alpaca_broker import Leg, OrderInfo, OrderSpec
from horizon_trader.execution.ledger import Ledger

NY = ZoneInfo("America/New_York")
PREFIXES = {"tqqq": "ALPACA_JOURNAL_TQQQ", "option": "ALPACA_JOURNAL_OPTIONS"}
LEDGERS = {"tqqq": "journal_tqqq_alpaca", "option": "journal_qqq1dte_alpaca"}
START_CASH = {"tqqq": 5000.0, "option": 30000.0}  # virtual ledger cash per account
IB_CLIENT_ID = 37  # IBKR read-only NBBO for option/stock quotes
ITM_SD = 1.0  # strike about one standard deviation of the move to expiry in the money
STRADDLE_TO_SD = 0.798  # ATM straddle ~= sqrt(2/pi) x sd x spot x 2 -> sd = straddle / (0.798 S)
MAX_SPREAD = 0.15  # skip an option quoted wider than 15% of its mid
STEPS = 4  # limit reprices from the mid to the far side
WAIT = 15.0  # seconds per limit price
CID = "jt"  # client_order_id prefix


class GuardError(RuntimeError):
    pass


def folder(root: Path | None = None) -> Path:
    return (root or config.data_dir() / "live") / "journal_trade"


def load_state(root: Path | None = None) -> dict:
    path = folder(root) / "state.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"orders": {}, "days": {}}


def save_state(state: dict, root: Path | None = None) -> None:
    path = folder(root) / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, default=float), encoding="utf-8")
    tmp.replace(path)


def mid(q: tuple[float, float]) -> float | None:
    bid, ask = q
    return (bid + ask) / 2 if bid > 0 and ask >= bid else None


# ---------------------------------------------------------------- contract choice


def pick_contracts(market, broker, today: str) -> dict:
    """Today's ~1 sd ITM call and put on the next QQQ expiry, with the straddle-based sd."""
    expiries = [e for e in market.expiries("QQQ") if e > today]
    if not expiries:
        raise GuardError("no QQQ expiry after today")
    nxt = expiries[0]
    if (date.fromisoformat(nxt) - date.fromisoformat(today)).days > 4:
        raise GuardError(f"next QQQ expiry {nxt} is not the next session")
    calls, puts = market.chain("QQQ", nxt)
    spot = mid(broker.stock_quote("QQQ")) or float(market.spot("QQQ"))
    k_atm = float(calls["strike"].iloc[(calls["strike"] - spot).abs().argmin()])
    c_atm = calls.loc[calls["strike"] == k_atm, "contractSymbol"].iloc[0]
    p_atm = puts.loc[puts["strike"] == k_atm, "contractSymbol"].iloc[0]
    q = broker.option_quotes([c_atm, p_atm])
    straddle = (mid(q[c_atm]) or 0) + (mid(q[p_atm]) or 0)
    if straddle <= 0:
        raise GuardError("no ATM straddle quote")
    sd = straddle / (STRADDLE_TO_SD * spot)

    def nearest(book: pd.DataFrame, target: float) -> pd.Series:
        return book.iloc[(book["strike"] - target).abs().argmin()]

    c = nearest(calls, spot * (1 - ITM_SD * sd))
    p = nearest(puts, spot * (1 + ITM_SD * sd))
    return {"expiry": nxt, "spot": spot, "sd": sd, "straddle": straddle,
            "call": str(c["contractSymbol"]), "call_strike": float(c["strike"]),
            "put": str(p["contractSymbol"]), "put_strike": float(p["strike"]),
            "quote_source": getattr(broker, "last_quote_source", "")}  # fmt: skip


# ---------------------------------------------------------------- orders


def wait_final(broker, cid: str, seconds: float, sleep: Callable) -> OrderInfo | None:
    info, waited = broker.order(cid), 0.0
    while info is not None and not info.final and waited < seconds:
        sleep(1.0)
        waited += 1.0
        info = broker.order(cid)
    return info


def cents(px: float, side: str) -> float:
    """A limit in whole cents, rounded toward the far side (up for buys, down for sells), so
    the last step at the ask/bid is never a hair inside it."""
    f = math.ceil if side == "buy" else math.floor
    return max(f(round(px * 100, 6)) / 100, 0.01)


def work_option(
    broker, cid: str, symbol: str, side: str, intent: str, qty: int, sleep: Callable,
    market_last: bool,
) -> tuple[OrderInfo | None, list[str]]:  # fmt: skip
    """Limit from the mid toward the far side in STEPS; optionally a market order last."""
    sent = []
    for i in range(STEPS + 1):
        q = broker.option_quotes([symbol])[symbol]
        m = mid(q)
        if m is None:
            break
        far = q[1] if side == "buy" else q[0]
        px = cents(m + (far - m) * i / STEPS, side)
        c = f"{cid}-{i}"
        broker.submit(OrderSpec(c, (Leg(symbol, side, intent),), qty, px))
        sent.append(c)
        info = wait_final(broker, c, WAIT, sleep)
        if info is not None and info.filled_qty >= qty:
            return info, sent
        broker.cancel(c)
        info = broker.order(c)
        if info is not None and info.filled_qty >= qty:
            return info, sent
    if market_last:
        c = f"{cid}-mkt"
        broker.submit(OrderSpec(c, (Leg(symbol, side, intent),), qty, None))
        sent.append(c)
        info = wait_final(broker, c, 30.0, sleep)
        if info is not None and info.filled_qty >= qty:
            return info, sent
    return None, sent


def work_stock(broker, cid: str, symbol: str, qty: float, sleep: Callable,
               tries: int = 3) -> tuple[bool, list[str], float | None]:  # fmt: skip
    """Market order (day) for what's still unfilled, resent up to `tries` times if it hasn't
    filled within 30 s. Returns (all filled, client ids sent, last fill price)."""
    side, sent = ("buy" if qty > 0 else "sell"), []
    remaining, price = abs(qty), None
    for i in range(tries):
        c = f"{cid}-{i}"
        broker.submit(OrderSpec(c, (Leg(symbol, side),), remaining, None))
        sent.append(c)
        info = wait_final(broker, c, 30.0, sleep)
        if info is not None and not info.final:
            broker.cancel(c)
            info = broker.order(c)
        if info is not None and info.filled_qty > 0:
            remaining -= info.filled_qty
            price = info.avg_price
        if remaining < 1e-9:
            return True, sent, price
    return False, sent, price


# ---------------------------------------------------------------- booking


def book_order(state: dict, ledgers: dict[str, Ledger], brokers: dict, cid: str) -> bool:
    """Book a filled order into its ledger once (orders are remembered in state['orders'])."""
    o = state["orders"].get(cid)
    if o is None or o.get("booked"):
        return False
    info = brokers[o["ledger"]].order(cid)
    if info is None or info.filled_qty <= 0 or not info.final:
        if info is not None and info.final:
            o["booked"] = True  # cancelled or expired unfilled: nothing to book
        return False
    sign = 1 if o["side"] == "buy" else -1
    ledgers[o["ledger"]].apply_fill(  # options in contracts: the ledger applies the 100x
        time=info.filled_at or "", source="alpaca", symbol=o["symbol"],
        quantity=sign * info.filled_qty, price=float(info.avg_price),
        commission=0.0, modeled_commission=0.0, ref_price=o.get("ref", math.nan),
        exec_id=f"alpaca:{cid}",
    )  # fmt: skip
    o["booked"] = True
    o["filled_qty"], o["price"] = info.filled_qty, info.avg_price
    return True


def remember(state: dict, cids: list[str], ledger: str, symbol: str, side: str, ref) -> None:
    for c in cids:
        state["orders"][c] = {"ledger": ledger, "symbol": symbol, "side": side, "ref": ref,
                              "booked": False}  # fmt: skip


def expected(ledgers: dict[str, Ledger]) -> dict[str, float]:
    out: dict[str, float] = {}
    for led in ledgers.values():
        for s, q in led.holdings.items():
            out[s] = out.get(s, 0.0) + q
    return out


def reconcile(ledgers: dict[str, Ledger], actual: dict[str, float], account: str = "") -> None:
    exp = expected(ledgers)
    gaps = {s: (exp.get(s, 0.0), actual.get(s, 0.0)) for s in sorted(exp.keys() | actual.keys())
            if abs(exp.get(s, 0.0) - actual.get(s, 0.0)) > 1e-6}  # fmt: skip
    if gaps:
        lines = "; ".join(f"{s}: ours {e:+g}, Alpaca {a:+g}" for s, (e, a) in gaps.items())
        where = f" in the {account} account" if account else ""
        raise GuardError(f"positions don't reconcile{where}, fix before trading: {lines}")


# ---------------------------------------------------------------- the daily run


def signal(today: str, loader: Callable) -> tuple[str, str]:
    """(direction, why) from journal v2's vote for QQQ 1 day: up, down or none."""
    rec = loader(today)
    if rec is None:
        return "none", "no v2 vote yet"
    v = rec.get("vote", {}).get("QQQ_1")
    if not v:
        return "none", "vote has no QQQ 1-day call"
    by = ", ".join(f"{s} {m['direction']} {m['p_up']}%" for s, m in v["by_model"].items())
    return v["direction"], by or "no model answered"


def run(brokers: dict, market, *, today: str | None = None, exit_only: bool = False,
        loader: Callable | None = None, sleep: Callable = time.sleep,
        root: Path | None = None) -> dict:  # fmt: skip
    """`brokers`: {"tqqq": AlpacaPaper, "option": AlpacaPaper}, one paper account each."""
    from horizon_trader.execution.ibkr_broker import kill_switch_path

    today = today or datetime.now(NY).strftime("%Y-%m-%d")
    if loader is None:
        from horizon_trader.agents.journal_v2 import read_vote as loader
    ob, tb = brokers["option"], brokers["tqqq"]
    session = ob.session(today)
    if session is None:
        print(f"{today}: market closed")
        return {"status": "closed"}
    if session[1] != "16:00":
        exit_only = True
        print(f"{today}: early close at {session[1]}: exits only")
    killed = kill_switch_path().exists()
    if killed:
        print("kill switch ON: exits only")
    state = load_state(root)
    ledgers = {k: Ledger.load(n, START_CASH[k], root) for k, n in LEDGERS.items()}
    booked = sum(book_order(state, ledgers, brokers, c) for c in list(state["orders"]))
    if booked:
        print(f"{booked} earlier fills booked")
    for key in LEDGERS:
        reconcile({key: ledgers[key]}, brokers[key].positions(), PREFIXES[key])
    day = state["days"].setdefault(today, {})
    out = {"date": today, "opened": [], "closed": [], "problems": []}

    # yesterday's controls: quote its call and put now, before anything is sold
    prev = [d for d in sorted(state["days"]) if d < today and "controls" in state["days"][d]]
    if prev and "exit" not in state["days"][prev[-1]]["controls"]:
        ctl = state["days"][prev[-1]]["controls"]
        syms = [ctl["call"], ctl["put"]]
        q = ob.option_quotes(syms)
        ctl["exit"] = {s: mid(q.get(s, (0, 0))) for s in syms} | {
            "TQQQ": mid(tb.stock_quote("TQQQ")),
            "time": datetime.now(NY).strftime("%H:%M"),
        }

    direction, why = ("none", "exits only") if exit_only or killed else signal(today, loader)
    day.update({"signal": direction, "why": why})
    print(f"{today}: decision {direction} ({why})")

    # ---- options: sell what is held, then buy today's
    opt = ledgers["option"]
    for sym, q in list(opt.holdings.items()):
        n = int(round(q))
        info, sent = work_option(ob, f"{CID}-{today}-sell-{sym}", sym, "sell", "sell_to_close",
                                 n, sleep, market_last=True)  # fmt: skip
        remember(state, sent, "option", sym, "sell", None)
        for c in sent:
            book_order(state, ledgers, brokers, c)
        if info is None:
            out["problems"].append(f"could not sell {sym}")
        else:
            out["closed"].append(f"{sym} x{n} at {info.avg_price}")
    if not exit_only and not killed:
        try:
            pick = pick_contracts(market, ob, today)
            q = ob.option_quotes([pick["call"], pick["put"]])
            day["controls"] = {"call": pick["call"], "put": pick["put"], "entry": {
                s: mid(q.get(s, (0, 0))) for s in (pick["call"], pick["put"])} | {
                "TQQQ": mid(tb.stock_quote("TQQQ"))}, **{k: pick[k] for k in (
                "expiry", "spot", "sd", "straddle", "call_strike", "put_strike", "quote_source")},
                "time": datetime.now(NY).strftime("%H:%M")}  # fmt: skip
        except Exception as exc:  # noqa: BLE001 - no option today, but TQQQ still moves
            pick = None
            out["problems"].append(f"contract choice: {exc!r}")
        if pick and direction in ("up", "down"):
            sym = pick["call"] if direction == "up" else pick["put"]
            bid, ask = q.get(sym, (0.0, 0.0))
            m = mid((bid, ask))
            if m is None or (ask - bid) / m > MAX_SPREAD:
                out["problems"].append(
                    f"{sym} quote {bid}/{ask} too wide or missing: no option today"
                )
            elif ask * 100 > opt.cash:
                out["problems"].append(f"{sym} at {ask} costs more than the ledger's cash")
            else:
                info, sent = work_option(ob, f"{CID}-{today}-buy", sym, "buy", "buy_to_open", 1,
                                         sleep, market_last=False)  # fmt: skip
                remember(state, sent, "option", sym, "buy", m)
                for c in sent:
                    book_order(state, ledgers, brokers, c)
                if info is None:
                    out["problems"].append(f"no fill buying {sym} (limit up to the ask)")
                else:
                    out["opened"].append(f"{sym} x1 at {info.avg_price}")

    # ---- TQQQ: move to the target (held close to close)
    tq = ledgers["tqqq"]
    bid, ask = tb.stock_quote("TQQQ")
    m = mid((bid, ask))
    cur = tq.holdings.get("TQQQ", 0.0)
    target = 0.0
    if m is not None and direction in ("up", "down"):
        equity = tq.equity({"TQQQ": m})
        if direction == "up":
            target = float(math.floor(equity / ask))
        else:
            flags = tb.asset("TQQQ")
            if flags.get("shortable") and flags.get("easy_to_borrow"):
                target = -float(math.floor(equity / bid))
            else:
                out["problems"].append("TQQQ not shortable / easy to borrow today: flat")
    legs = [target] if cur == 0 or (cur > 0) == (target > 0) or target == 0 else [0.0, target]
    for i, tgt in enumerate(legs):
        before = tq.holdings.get("TQQQ", 0.0)
        delta = tgt - before
        if abs(delta) < 1:
            continue
        ok, sent, px = work_stock(tb, f"{CID}-{today}-tqqq{i}", "TQQQ", delta, sleep)
        remember(state, sent, "tqqq", "TQQQ", "buy" if delta > 0 else "sell", m)
        for c in sent:
            book_order(state, ledgers, brokers, c)
        if not ok:
            out["problems"].append(f"TQQQ order for {delta:+g} not fully filled")
            break
        (out["opened"] if abs(tgt) > abs(before) else out["closed"]).append(
            f"TQQQ {delta:+g} at {px}"
        )

    # ---- marks, equity, state
    for key, led in ledgers.items():
        marks = brokers[key].position_marks()
        prices = {s: marks.get(s, 0.0) for s in led.holdings}
        if "TQQQ" in prices and m is not None:
            prices["TQQQ"] = m
        eq = led.record_equity(today, prices)
        led.save()
        print(f"{LEDGERS[key]}: equity ${eq:,.2f}")
    day["result"] = out
    save_state(state, root)
    for line in out["opened"]:
        print(f"opened: {line}")
    for line in out["closed"]:
        print(f"closed: {line}")
    for line in out["problems"]:
        print(f"ERROR: {line}")
    return out


# ---------------------------------------------------------------- controls report


def controls(state: dict) -> pd.DataFrame:
    """Per day with an exit quote: per-contract P&L of the call (always-up), the put
    (always-down) and the vote's side, plus TQQQ's return, all at mid prices."""
    rows = []
    for d, rec in sorted(state["days"].items()):
        c = rec.get("controls")
        if not c or "exit" not in c:
            continue
        e, x = c["entry"], c["exit"]
        call = (x.get(c["call"]) or 0) - (e.get(c["call"]) or 0)
        put = (x.get(c["put"]) or 0) - (e.get(c["put"]) or 0)
        sig = rec.get("signal", "none")
        tq = (x["TQQQ"] / e["TQQQ"] - 1) if e.get("TQQQ") and x.get("TQQQ") else math.nan
        side = 1 if sig == "up" else -1 if sig == "down" else 0
        rows.append({"date": d, "signal": sig, "call $": 100 * call, "put $": 100 * put,
                     "vote $": 100 * (call if side > 0 else put if side < 0 else 0.0),
                     "TQQQ %": 100 * tq, "vote TQQQ %": 100 * tq * side})  # fmt: skip
    return pd.DataFrame(rows)


def status(root: Path | None = None) -> None:
    state = load_state(root)
    for k, name in LEDGERS.items():
        led = Ledger.load(name, START_CASH[k], root)
        print(f"{name}: cash ${led.cash:,.2f}, holdings {led.holdings}")
    t = controls(state)
    if t.empty:
        print("no completed control days yet")
        return
    print(t.to_string(index=False, float_format=lambda v: f"{v:+.2f}"))
    print(t[["call $", "put $", "vote $", "TQQQ %", "vote TQQQ %"]].sum().round(2).to_string())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("command", choices=["run", "status"])
    p.add_argument("--exit-only", action="store_true", help="close everything, open nothing")
    a = p.parse_args()
    if a.command == "status":
        status()
        return
    config.require_ops("journal trade run")
    from horizon_trader.agents.market import YahooMarket
    from horizon_trader.datasources.ibkr_quotes import IBKRQuotes
    from horizon_trader.execution.alpaca_broker import AlpacaPaper

    quotes = IBKRQuotes(client_id=IB_CLIENT_ID)
    brokers = {k: AlpacaPaper(prefix, live_quotes=quotes) for k, prefix in PREFIXES.items()}
    level = brokers["option"].account()["options_level"]
    if level < 2:
        raise SystemExit(f"{PREFIXES['option']} paper account options level {level}: need 2+")
    try:
        out = run(brokers, YahooMarket(quotes=quotes), exit_only=a.exit_only)
    except GuardError as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(1) from exc
    if out.get("problems"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
