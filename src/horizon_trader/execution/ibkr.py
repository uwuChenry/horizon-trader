"""IBKR connection via ib_async. For now: a read-only connection check.

    uv run python -m horizon_trader.execution.ibkr

Reads IB_HOST / IB_PORT / IB_CLIENT_ID from .env. Connects with readonly=True, so it
cannot place orders. The order-placing Broker adapter comes next (phase 4).
"""

from __future__ import annotations

import math
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from ib_async import IB

import horizon_trader.config  # noqa: F401  (loads .env)

SUMMARY_TAGS = ("NetLiquidation", "TotalCashValue", "BuyingPower", "AvailableFunds")


REQUEST_TIMEOUT = 60.0  # seconds; ib_async's default (0) waits forever on a stuck Gateway

# "No market data during competing live session": the paper login shares the live user's
# data subscriptions, and a live session (TWS, IBKR Desktop, phone app) open anywhere takes
# them. Scanner, history and quote requests then time out; data resumes by itself once the
# live session logs out (2026-11-11: 12:44-13:02 ET). Hit 2026-11-13 and 2026-11-16.
MARKET_DATA_IN_USE = 10197
DATA_IN_USE_NOTE = "IBKR market data in use by a live IBKR login (error 10197)"


def connect(readonly: bool = True, client_id: int | None = None) -> IB:
    """`client_id` overrides IB_CLIENT_ID so tools can run next to the daily run.

    Every blocking request gets REQUEST_TIMEOUT: on 2026-11-10 the Gateway stopped answering
    at ~15:43 and requests without a timeout (options capture, orb sync) hung until it
    restarted at 23:42. Callers may lower it."""
    ib = IB()
    ib.connect(
        host=os.environ.get("IB_HOST", "127.0.0.1"),
        port=int(os.environ.get("IB_PORT", "4002")),
        clientId=client_id or int(os.environ.get("IB_CLIENT_ID", "1")),
        readonly=readonly,
        timeout=10,
    )
    ib.RequestTimeout = REQUEST_TIMEOUT
    return ib


def _marker(today=None):
    from horizon_trader.config import data_dir

    today = today or datetime.now(ZoneInfo("America/New_York")).date()
    return data_dir() / "logs" / f"{today}-ibkr-10197.alerted"


def _priced(ticker) -> bool:
    prices = (getattr(ticker, k, None) for k in ("bid", "ask", "last"))
    return any(isinstance(p, (int, float)) and math.isfinite(p) and p > 0 for p in prices)


def market_data_blocked(ib, symbol: str = "SPY", wait: float = 6.0, today=None) -> str:
    """Why IBKR market data looks taken by a live login (error 10197), or "" if it doesn't.

    Used to classify a timeout after the fact, in market hours. IBKR does not answer a new
    request with 10197 right away: it re-sends it every 6-16 minutes (2026-11-20: 09:24, then
    09:40, 09:46, ...), so a short probe alone misses it. In order: another job already saw
    10197 today (the alert marker); 10197 arrives on a SPY quote; the SPY subscription is
    accepted but no price arrives at all. A failing probe (stuck Gateway) returns "", so the
    caller re-raises its original error."""
    from ib_async import Stock

    if _marker(today).exists():
        return f"10197 already seen today ({_marker(today).name})"
    seen: list[int] = []

    def on_error(req_id, code, *rest):
        if code == MARKET_DATA_IN_USE:
            seen.append(code)

    ib.errorEvent += on_error
    stock = Stock(symbol, "SMART", "USD")
    try:
        ib.qualifyContracts(stock)
        ticker = ib.reqMktData(stock, "", False, False)
        deadline = time.monotonic() + wait
        while not seen and not _priced(ticker) and time.monotonic() < deadline:
            ib.sleep(0.25)
        ib.cancelMktData(stock)
    except Exception:  # noqa: BLE001 - a stuck Gateway: let the caller raise its own error
        return f"10197 on a {symbol} quote" if seen else ""
    finally:
        ib.errorEvent -= on_error
    if seen:
        return f"10197 on a {symbol} quote"
    if not _priced(ticker):
        return f"no {symbol} price in {wait:g} s"
    return ""


def alert_market_data_in_use(where: str, send=None, today=None) -> bool:
    """One urgent alert per day (marker data/logs/<date>-ibkr-10197.alerted), whichever job
    sees it first. Returns True if this call raised the alert. Never raises."""
    marker = _marker(today)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        with open(marker, "x", encoding="utf-8") as f:  # atomic: only the first caller wins
            f.write(f"{datetime.now(ZoneInfo('America/New_York')):%H:%M:%S} {where}\n")
    except FileExistsError:
        return False
    except OSError as exc:
        print(f"(10197 marker not written: {exc!r})", flush=True)
    title = "IBKR paper data blocked: a live IBKR login is using it"
    body = (
        f"Seen by {where} (error 10197: no market data during competing live session).\n"
        "A live IBKR session (TWS, IBKR Desktop or the phone app) holds the market data the "
        "paper Gateway shares. While it stays logged in: ORB skips the day, option chains fall "
        "back to Yahoo (delayed, no greeks), QQQ noise and the contest trader use Alpaca IEX.\n"
        "Log out of the live session; paper data comes back by itself."
    )
    try:
        if send is None:
            from horizon_trader.ops.notify import send
        send(title, body, "urgent")
    except BaseException as exc:  # noqa: BLE001 - SystemExit when no channel is configured
        print(f"(alert not sent: {exc!r})", flush=True)
    return True


def main() -> None:
    port = os.environ.get("IB_PORT", "4002")
    try:
        ib = connect(readonly=True)
    except (ConnectionRefusedError, TimeoutError, OSError) as e:
        raise SystemExit(
            f"Could not connect on port {port}: {e!r}\n"
            "Is IB Gateway/TWS running and logged in to the PAPER account, with the API "
            "enabled and the port matching IB_PORT (Gateway paper 4002, TWS paper 7497)?"
        ) from None

    try:
        accounts = ib.managedAccounts()
        print(f"connected: accounts {accounts}")
        if not all(a.startswith("D") for a in accounts):
            print("WARNING: paper account IDs usually start with 'D'. This may be a LIVE account.")
        for v in ib.accountSummary():
            if v.tag in SUMMARY_TAGS:
                print(f"  {v.tag:<16} {float(v.value):>12,.2f} {v.currency}")
        positions = ib.positions()
        print(f"positions: {len(positions)}")
        for p in positions:
            print(f"  {p.contract.symbol:<6} {p.position:>10} @ {p.avgCost:,.2f}")
    finally:
        ib.disconnect()


if __name__ == "__main__":
    main()
