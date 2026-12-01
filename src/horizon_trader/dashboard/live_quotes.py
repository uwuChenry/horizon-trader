"""Live prices for the Live pages, from Alpaca's free market data. Read-only, fetched on demand.

The ledgers are marked when their jobs run (most at 18:00), so between runs the pages would show
the last close. When a page asks, this prices every held symbol now:

    stocks, regular session   the latest IEX trade (real time; one exchange, within a few cents
                              of the consolidated tape on large caps)
    stocks, just after close  the 15-minute-delayed SIP feed's latest regular-session trade
    stocks, otherwise         the last finished session's close from the delayed SIP feed, which
                              is the official close (equal to Massive's on 10 names, 2026-12-01;
                              IEX's own daily close is not)
    options                   the free indicative feed's bid/ask midpoint (approximate: OPRA is
                              a paid plan)

Nothing polls in the background: a page request fetches the symbols it needs (3 small HTTP
calls) and the answer is reused for TTL seconds, so an open dashboard tab costs at most 3 calls a
minute and a closed one none. Any failure (no keys, network, a symbol Alpaca doesn't know) leaves
those symbols on the ledger's own marks. Display only: never an input to an order.

Keys: the first Alpaca paper pair in .env (ALPACA_API_KEY first; market data is free on any
account). HT_LIVE_QUOTES=0 turns it off; the tests do, so they never touch the network.
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date

import pandas as pd

from horizon_trader.execution.ledger import is_option

log = logging.getLogger(__name__)

NY = "America/New_York"
BASE = "https://data.alpaca.markets"
TTL = 60.0  # seconds a fetched price is reused (the pages refresh every minute)
TIMEOUT = 3.0  # per HTTP call; a failure skips the rest of that fetch
SETTLE = pd.Timedelta(minutes=20)  # the delayed feed carries the closing print by close + 20 min
CHUNK = 100  # symbols per request

Getter = Callable[[str, dict, tuple[str, str]], dict]


def keys(env=None) -> tuple[str, str] | None:
    """(key, secret) of the first Alpaca paper pair (PK... keys only), ALPACA_API_KEY first."""
    env = os.environ if env is None else env
    found = sorted(k[:-8] for k in env if k.startswith("ALPACA") and k.endswith("_API_KEY"))
    for prefix in dict.fromkeys(["ALPACA", *found]):
        key = env.get(f"{prefix}_API_KEY", "").strip()
        secret = env.get(f"{prefix}_SECRET_KEY", "").strip()
        if key.startswith("PK") and secret:
            return key, secret
    return None


def enabled(env=None) -> bool:
    env = os.environ if env is None else env
    off = env.get("HT_LIVE_QUOTES", "").strip().lower() in ("0", "false", "off", "no")
    return not off and keys(env) is not None


def close_time(day: date) -> str:
    """NYSE closing time on `day` (13:00 on the early-close days ops.jobs lists)."""
    from horizon_trader.ops.jobs import EARLY_CLOSES

    return "13:00" if day in EARLY_CLOSES else "16:00"


def _session(day: date) -> tuple[pd.Timestamp, pd.Timestamp]:
    return (pd.Timestamp(f"{day} 09:30", tz=NY), pd.Timestamp(f"{day} {close_time(day)}", tz=NY))


def _ny(stamp) -> pd.Timestamp | None:
    if not stamp:
        return None
    try:
        return pd.Timestamp(stamp).tz_convert(NY)
    except (ValueError, TypeError):
        return None


def _price(value) -> float | None:
    try:
        px = float(value)
    except (TypeError, ValueError):
        return None
    return px if math.isfinite(px) and px > 0 else None


def _mark(price: float, when: pd.Timestamp, source: str) -> dict:
    return {"price": price, "date": when.strftime("%Y-%m-%d"), "time": when.isoformat(),
            "source": source, "live": True}  # fmt: skip


def stock_mark(iex: dict | None, sip: dict | None, now: pd.Timestamp) -> dict | None:
    """The best price for one stock now, from its IEX and delayed-SIP snapshots (module doc)."""
    today = now.date()
    open_, close = _session(today)

    def in_session(trade: dict) -> pd.Timestamp | None:
        t = _ny(trade.get("t"))
        return t if t is not None and open_ <= t < close and _price(trade.get("p")) else None

    trade = (iex or {}).get("latestTrade") or {}
    t = in_session(trade)
    if open_ <= now < close and t is not None:
        return _mark(_price(trade["p"]), t, "Alpaca IEX, real time")
    trade = (sip or {}).get("latestTrade") or {}
    t = in_session(trade)
    if now < close + SETTLE and t is not None:
        return _mark(_price(trade["p"]), t, "Alpaca SIP, 15-min delayed")
    for name in ("dailyBar", "prevDailyBar"):  # newest finished session
        bar = (sip or {}).get(name) or {}
        t, px = _ny(bar.get("t")), _price(bar.get("c"))
        if t is None or px is None:
            continue
        day = t.date()
        if day < today or (day == today and now >= close):
            return _mark(px, _session(day)[1], "Alpaca SIP close")
    return None


def option_mark(snap: dict | None) -> dict | None:
    """Midpoint of the indicative bid/ask (both must be positive)."""
    quote = (snap or {}).get("latestQuote") or {}
    bid, ask, t = _price(quote.get("bp")), _price(quote.get("ap")), _ny(quote.get("t"))
    if bid is None or ask is None or ask < bid or t is None:
        return None
    return _mark((bid + ask) / 2, t, "Alpaca indicative mid")


def http_get(path: str, params: dict, auth: tuple[str, str]) -> dict:
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    headers = {"APCA-API-KEY-ID": auth[0], "APCA-API-SECRET-KEY": auth[1]}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as r:
        return json.loads(r.read())


def fetch(symbols: list[str], now: pd.Timestamp, auth: tuple[str, str],
          get: Getter = http_get) -> dict[str, dict]:  # fmt: skip
    """Live marks for `symbols`; whatever fails or is unknown is simply missing."""
    out: dict[str, dict] = {}
    stocks = [s for s in symbols if not is_option(s)]
    options = [s for s in symbols if is_option(s)]
    try:
        for i in range(0, len(stocks), CHUNK):
            chunk = ",".join(stocks[i : i + CHUNK])
            iex = get("/v2/stocks/snapshots", {"symbols": chunk, "feed": "iex"}, auth)
            sip = get("/v2/stocks/snapshots", {"symbols": chunk, "feed": "delayed_sip"}, auth)
            for s in stocks[i : i + CHUNK]:
                m = stock_mark(iex.get(s), sip.get(s), now)
                if m:
                    out[s] = m
        for i in range(0, len(options), CHUNK):
            chunk = ",".join(options[i : i + CHUNK])
            got = get("/v1beta1/options/snapshots", {"symbols": chunk, "feed": "indicative"}, auth)
            for s, snap in (got.get("snapshots") or {}).items():
                m = option_mark(snap)
                if m:
                    out[s] = m
    except Exception as exc:  # display only: never let a quote failure break a page
        log.warning("live quotes failed (%s: %s); ledger marks shown", type(exc).__name__, exc)
    return out


_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def marks(symbols, now: pd.Timestamp | None = None, env=None,
          get: Getter = http_get) -> dict[str, dict] | None:  # fmt: skip
    """{symbol: {price, date, time, source, live}} for the symbols Alpaca could price now; None
    when live quotes are off (HT_LIVE_QUOTES=0 or no Alpaca paper keys). Symbols fetched less
    than TTL seconds ago (priced or not) are not asked again."""
    if not enabled(env):
        return None
    wanted = sorted({str(s) for s in symbols if s})
    clock = time.monotonic()
    with _lock:  # one fetch at a time: concurrent page loads reuse it
        stale = [s for s in wanted if s not in _cache or clock - _cache[s][0] >= TTL]
        if stale:
            got = fetch(stale, now or pd.Timestamp.now(tz=NY), keys(env), get)
            for s in stale:
                _cache[s] = (clock, got.get(s))
        return {s: _cache[s][1] for s in wanted if _cache[s][1] is not None}
