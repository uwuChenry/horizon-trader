"""Daily option-chain snapshot from IBKR: our own options history, built forward.

    uv run python -m horizon_trader.datasources.ibkr_options_log capture [--only SPY QQQ]
    uv run python -m horizon_trader.datasources.ibkr_options_log check     # coverage per day
    uv run python -m horizon_trader.datasources.ibkr_options_log zero_dte [--slot open|close]

zero_dte (scheduled 09:40 and 15:50 ET): today's expiry for SPY/QQQ (config `zero_dte:`), every
listed strike within +-4%, into data/ibkr/options/0dte/<date>/<slot>_<SYM>.parquet. It measures
what 0DTE options really cost at the open and near the close (research/short_dte_spreads).

IBKR serves no history for expired options, so a chain not captured on a day is lost for good.
Run during market hours (scheduled weekdays 15:40 ET): single-stock options stop at 16:00.

For each underlying in config/options_log.yaml (plus any the forecast journal has open
positions in): the next few weekly and monthly expiries, strikes on a moneyness grid around the
price, and per contract bid/ask/sizes, last, volume, open interest and IBKR's model greeks/IV.
Written to data/ibkr/options/<date>/<UNDERLYING>.parquet with a manifest.json; an underlying
already captured that day is skipped (re-run to fill gaps), unless IBKR quoted under THIN of
its chain: that alerts and a re-run retries it. READ-ONLY: `readonly=True` connection with its
own client id; it never places an order.

Data gap: IBKR files from 2026-11-05 to 2026-11-23 hold quotes for only ~25% of their rows
(the first ~100 contracts per underlying, i.e. mostly the nearest expiry; see snapshot_rows).
The 2026-11-20 files are a complete Yahoo fallback.

Fallback: an underlying IBKR can't quote (Gateway down, or error 10197 while a live IBKR login
holds the shared market data) is taken from Yahoo instead: same expiries and strike grid,
option quotes ~15 min delayed, no greeks/sizes, every row `source="yahoo"` (IBKR rows say
"ibkr"). The job then exits 1 so it alerts; a re-run retries IBKR for the Yahoo names.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import time
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from horizon_trader import config

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
CLIENT_ID = 33  # journal quotes use 31; keep ids distinct so both can run
CHUNK = 80  # contracts per batch; fits next to the observer's 60 stock lines (no error 101)
WAIT = 12.0  # at most this many seconds per batch ...
SETTLE = 2.0  # ... and stop once no new quote or greeks arrived for this long
THIN = 0.7  # an IBKR capture quoting less than this share of its contracts alerts and is retried
GENERIC_TICKS = "100,101"  # option volume, open interest
# 0DTE capture (`zero_dte`, scheduled 09:40 and 15:50 ET): its own client id, and smaller batches
# because at 09:40 the observer's 60 stock lines, ORB and the contest watch are all streaming.
ZERO_CLIENT_ID = 36
ZERO_CHUNK = 40
ZERO_DEFAULTS = {"underlyings": ["SPY", "QQQ"], "band": 0.04}


def settings() -> dict:
    path = config.REPO_ROOT / "config" / "options_log.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def out_dir(day: str) -> Path:
    return config.data_dir() / "ibkr" / "options" / day


def journal_underlyings() -> list[str]:
    """Underlyings of the forecast journal's open positions (so we log what it holds)."""
    path = config.data_dir() / "journal" / "book.json"
    if not path.exists():
        return []
    positions = json.loads(path.read_text(encoding="utf-8")).get("positions", [])
    return sorted({p["underlying"] for p in positions if p.get("status") == "open"})


# ---------- what to request (pure, tested) ----------


def is_monthly(d: date) -> bool:
    """Standard monthly expiry: the third Friday. (When that Friday is a holiday the monthly
    moves to Thursday and is missed here; the weeklies still cover the near term.)"""
    return 15 <= d.day <= 21 and d.weekday() == 4


def select_expiries(expirations: list[str], today: date, weeklies: int, monthlies: int) -> list:
    """The next `weeklies` expiries after today plus the next `monthlies` third Fridays."""
    future = sorted(e for e in set(expirations) if datetime.strptime(e, "%Y%m%d").date() > today)
    near = future[:weeklies]
    later = [e for e in future[weeklies:] if is_monthly(datetime.strptime(e, "%Y%m%d").date())]
    return near + later[:monthlies]


def select_strikes(strikes: list[float], spot: float, band: float, step: float, dense: float):
    """Every listed strike within +-dense of spot, plus the nearest strike to each step of
    moneyness out to +-band."""
    listed = sorted(k for k in set(strikes) if abs(k / spot - 1) <= band + step)
    if not listed:
        return []
    keep = {k for k in listed if abs(k / spot - 1) <= dense}
    n = int(round(band / step))
    for i in range(-n, n + 1):
        target = spot * (1 + i * step)
        keep.add(min(listed, key=lambda k: abs(k - target)))
    return sorted(keep)


# ---------- IBKR ----------


def _num(x) -> float | None:
    """A price/size/IV, or None for missing: IBKR uses NaN and -1 for "no data"."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or v < 0 else v


def spot_price(ib, stock) -> float | None:
    t = ib.reqMktData(stock, "", False, False)
    deadline = time.monotonic() + WAIT
    try:
        while time.monotonic() < deadline:
            ib.sleep(0.25)
            px = _num(t.marketPrice()) if hasattr(t, "marketPrice") else None
            if px:
                return px
        return _num(getattr(t, "last", None)) or _num(getattr(t, "close", None))
    finally:
        ib.cancelMktData(stock)


def chain_params(ib, stock) -> tuple[list[str], list[float]]:
    """Expirations and strikes of the SMART chain whose trading class is the symbol itself."""
    chains = ib.reqSecDefOptParams(stock.symbol, "", "STK", stock.conId)
    best = [c for c in chains if c.exchange == "SMART" and c.tradingClass == stock.symbol]
    best = best or [c for c in chains if c.exchange == "SMART"] or chains
    if not best:
        return [], []
    return sorted(best[0].expirations), sorted(best[0].strikes)


def snapshot_rows(ib, contracts: list, captured: str) -> list[dict]:
    """Stream a batch, wait until quotes and greeks stop arriving, record them, release the lines.

    A fixed wait doesn't work: ib_async sends at most 45 messages a second, so a batch's
    requests queue behind the previous batch's cancels, and IBKR then takes 0.5-3 s per option
    quote. Until 2026-11-23 a fixed 3 s wait quoted only the first ~100 contracts of every
    underlying (the first batch and part of the second, i.e. the nearest expiry). Now: stop when
    every contract has a bid and greeks, or nothing new arrived for SETTLE seconds after the
    first quote, and after WAIT seconds at most."""
    tickers = [ib.reqMktData(c, GENERIC_TICKS, False, False) for c in contracts]
    start = changed = time.monotonic()
    seen = 0
    try:
        while time.monotonic() - start < WAIT:
            ib.sleep(0.25)
            got = sum(
                (_num(t.bid) is not None) + bool(getattr(t, "modelGreeks", None)) for t in tickers
            )
            now = time.monotonic()
            if got != seen:
                seen, changed = got, now
            if got == 2 * len(tickers) or (got and now - changed >= SETTLE):
                break
    finally:
        for c in contracts:
            ib.cancelMktData(c)
    rows = []
    for t in tickers:
        c, g = t.contract, getattr(t, "modelGreeks", None)
        oi = t.callOpenInterest if c.right == "C" else t.putOpenInterest
        rows.append({
            "captured_utc": captured, "underlying": c.symbol,
            "expiry": c.lastTradeDateOrContractMonth, "strike": float(c.strike),
            "right": c.right, "con_id": c.conId, "local_symbol": c.localSymbol,
            "bid": _num(t.bid), "ask": _num(t.ask), "bid_size": _num(t.bidSize),
            "ask_size": _num(t.askSize), "last": _num(t.last), "volume": _num(t.volume),
            "open_interest": _num(oi),
            "iv": _num(g.impliedVol) if g else None, "delta": g.delta if g else None,
            "gamma": g.gamma if g else None, "vega": g.vega if g else None,
            "theta": g.theta if g else None, "und_price": _num(g.undPrice) if g else None,
            "market_data_type": getattr(t, "marketDataType", None),
        })  # fmt: skip
    return rows


def capture_one(ib, symbol: str, today: date, cfg: dict) -> tuple[pd.DataFrame, dict]:
    from ib_async import Option, Stock

    stock = Stock(symbol, "SMART", "USD")
    if not ib.qualifyContracts(stock) or not stock.conId:
        return pd.DataFrame(), {"error": "could not qualify the underlying"}
    spot = spot_price(ib, stock)
    if not spot:
        return pd.DataFrame(), {"error": "no live underlying price (market closed or no data)"}
    expirations, strikes = chain_params(ib, stock)
    expiries = select_expiries(expirations, today, cfg["weeklies"], cfg["monthlies"])
    picked = select_strikes(strikes, spot, cfg["band"], cfg["grid_step"], cfg["dense_band"])
    candidates = [Option(symbol, e, k, r, "SMART", currency="USD", multiplier="100",
                         tradingClass=symbol)
                  for e in expiries for k in picked for r in ("C", "P")]  # fmt: skip
    # Not every strike lists for every expiry: qualification drops the ones that don't exist.
    contracts = []
    for i in range(0, len(candidates), 50):
        contracts += [c for c in ib.qualifyContracts(*candidates[i : i + 50]) if c and c.conId]
    captured = datetime.now(UTC).isoformat(timespec="seconds")
    rows = []
    for i in range(0, len(contracts), CHUNK):
        batch = snapshot_rows(ib, contracts[i : i + CHUNK], captured)
        rows += batch
        if i == 0 and all(r["bid"] is None and r["ask"] is None for r in batch):
            break  # no data at all (error 10197): don't sit out WAIT on every batch
    df = pd.DataFrame(rows)
    if len(df):
        df["spot"] = spot
        df["source"] = "ibkr"
    quoted = int((df["bid"].notna() & df["ask"].notna()).sum()) if len(df) else 0
    meta = {"spot": spot, "expiries": expiries, "strikes": len(picked),
            "contracts": len(contracts), "quoted": quoted, "captured_utc": captured,
            "source": "ibkr"}  # fmt: skip
    return df, meta


# ---------- Yahoo fallback ----------


def yahoo_capture(symbol: str, today: date, cfg: dict, yf=None) -> tuple[pd.DataFrame, dict]:
    """Fallback when IBKR has no data (Gateway down, or error 10197): Yahoo's chain for the
    same expiries and strike grid. Option quotes are ~15 minutes delayed and carry no greeks,
    sizes or con_id; rows are tagged source='yahoo' so research can keep them apart."""
    if yf is None:
        import yfinance as yf

        yf.set_tz_cache_location(str(config.data_dir() / "yfinance-cache"))
    ticker = yf.Ticker(symbol)
    spot = _num(ticker.fast_info["last_price"])
    if not spot:
        return pd.DataFrame(), {"error": "Yahoo: no underlying price"}
    by_code = {e.replace("-", ""): e for e in ticker.options}  # Yahoo lists 2026-11-20
    expiries = select_expiries(list(by_code), today, cfg["weeklies"], cfg["monthlies"])
    chains = {}
    for e in expiries:
        c = ticker.option_chain(by_code[e])
        chains[e] = pd.concat([c.calls.assign(right="C"), c.puts.assign(right="P")])
    strikes = sorted({float(k) for ch in chains.values() for k in ch["strike"]})
    picked = set(select_strikes(strikes, spot, cfg["band"], cfg["grid_step"], cfg["dense_band"]))
    captured = datetime.now(UTC).isoformat(timespec="seconds")
    rows = []
    for e, ch in chains.items():
        for r in ch[ch["strike"].astype(float).isin(picked)].itertuples(index=False):
            bid, ask = _num(r.bid), _num(r.ask)
            if not bid and not ask:  # Yahoo shows 0/0 for "no quote"
                bid = ask = None
            rows.append({
                "captured_utc": captured, "underlying": symbol, "expiry": e,
                "strike": float(r.strike), "right": r.right, "con_id": None,
                "local_symbol": r.contractSymbol, "bid": bid, "ask": ask, "bid_size": None,
                "ask_size": None, "last": _num(r.lastPrice), "volume": _num(r.volume),
                "open_interest": _num(r.openInterest), "iv": _num(r.impliedVolatility),
                "delta": None, "gamma": None, "vega": None, "theta": None, "und_price": None,
                "market_data_type": None, "last_trade_time": str(r.lastTradeDate),
            })  # fmt: skip
    df = pd.DataFrame(rows)
    if len(df):
        df["spot"] = spot
        df["source"] = "yahoo"
    quoted = int((df["bid"].notna() & df["ask"].notna()).sum()) if len(df) else 0
    meta = {"spot": spot, "expiries": expiries, "strikes": len(picked), "contracts": len(df),
            "quoted": quoted, "captured_utc": captured, "source": "yahoo",
            "note": "Yahoo fallback: option quotes ~15 min delayed, no greeks"}  # fmt: skip
    return df, meta


def capture(day: date | None = None, only: list[str] | None = None, ib=None, yahoo=None) -> dict:
    """IBKR first; any underlying IBKR can't quote falls back to Yahoo (`yahoo`, default
    `yahoo_capture`). A re-run retries IBKR for names that only have a Yahoo capture."""
    day = day or datetime.now(NY).date()
    yahoo = yahoo or yahoo_capture
    cfg = settings()
    names = only or sorted(set(cfg["underlyings"]) | set(journal_underlyings()))
    out = out_dir(day.isoformat())
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    manifest.setdefault("underlyings", {})
    manifest["config"] = cfg
    blob = json.dumps(cfg, sort_keys=True).encode()
    manifest["config_sha"] = hashlib.sha256(blob).hexdigest()[:12]
    own = ib is None
    no_ibkr = None
    if own:
        from horizon_trader.execution.ibkr import connect

        try:
            ib = connect(readonly=True, client_id=CLIENT_ID)
        except Exception as exc:  # noqa: BLE001 - Gateway down: Yahoo for every name
            ib, no_ibkr = None, f"no IBKR connection ({exc!r})"
    try:
        if ib is not None:
            ib.reqMarketDataType(1)  # live only: a delayed snapshot isn't worth storing
        for sym in names:
            path = out / f"{sym}.parquet"
            prev = manifest["underlyings"].get(sym, {})
            if path.exists() and not (prev.get("source") == "yahoo" or _thin(prev)):
                print(f"  {sym}: already captured")
                continue
            t0 = time.monotonic()
            df, meta = pd.DataFrame(), {"error": no_ibkr}
            if ib is not None:
                try:
                    df, meta = capture_one(ib, sym, day, cfg)
                except Exception as exc:  # noqa: BLE001 - one bad name shouldn't stop the rest
                    df, meta = pd.DataFrame(), {"error": repr(exc)}
            if path.exists() and _thin(prev) and (meta.get("quoted") or 0) <= prev["quoted"]:
                print(f"  {sym}: retry quoted {meta.get('quoted') or 0}, no more than the "
                      f"earlier {prev['quoted']}/{prev['contracts']}; keeping that")  # fmt: skip
                continue
            if not (len(df) and meta.get("quoted")):
                ibkr_error = meta.get("error") or "IBKR returned no quotes"
                if path.exists():  # a Yahoo capture from an earlier run today: keep it
                    print(f"  {sym}: IBKR still has no data ({ibkr_error}); keeping Yahoo")
                    continue
                try:
                    df, meta = yahoo(sym, day, cfg)
                except Exception as exc:  # noqa: BLE001
                    df, meta = pd.DataFrame(), {"error": f"Yahoo: {exc!r}"}
                if len(df) and meta.get("quoted"):
                    meta["ibkr_error"] = ibkr_error
                else:
                    meta = {"error": ibkr_error, "yahoo_error": meta.get("error", "no quotes")}
            meta["seconds"] = round(time.monotonic() - t0, 1)
            if len(df) and meta.get("quoted"):
                df.to_parquet(path, index=False)
            manifest["underlyings"][sym] = meta
            how = "via YAHOO " if meta.get("source") == "yahoo" else ""
            why = meta.get("ibkr_error") or meta.get("error") or ""
            print(f"  {sym}: {meta.get('quoted', 0)}/{meta.get('contracts', 0)} quoted {how}"
                  f"{why} ({meta['seconds']}s)", flush=True)  # fmt: skip
            manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    finally:
        if own and ib is not None:
            ib.disconnect()
    return manifest


# ---------- 0DTE: same-day expiry at the open and near the close ----------


def zero_dte_dir(day: str) -> Path:
    """Inside data/ibkr/options so it syncs with it; not a ????-??-?? folder, so the daily
    chain checks (check(), ops.health) don't count it."""
    return config.data_dir() / "ibkr" / "options" / "0dte" / day


def zero_dte_settings() -> dict:
    return {**ZERO_DEFAULTS, **(settings().get("zero_dte") or {})}


def slot_for(now: datetime) -> str:
    """'open' for the morning run (09:40), 'close' for the afternoon one (15:50)."""
    return "open" if now.hour < 12 else "close"


def zero_dte_strikes(strikes: list[float], spot: float, band: float) -> list[float]:
    """Every listed strike within +-band of spot (0DTE pricing needs the whole near curve)."""
    return sorted(k for k in set(strikes) if abs(k / spot - 1) <= band + 1e-9)  # inclusive


def _zero_quoted(df: pd.DataFrame) -> int:
    """Rows with an ask. A far out-of-the-money 0DTE near the close may show no bid at all,
    which is still a price (worthless), so the bid isn't required here."""
    return int(df["ask"].notna().sum()) if len(df) else 0


def capture_zero_dte_one(ib, symbol: str, today: date, band: float) -> tuple[pd.DataFrame, dict]:
    from ib_async import Option, Stock

    stock = Stock(symbol, "SMART", "USD")
    if not ib.qualifyContracts(stock) or not stock.conId:
        return pd.DataFrame(), {"error": "could not qualify the underlying"}
    spot = spot_price(ib, stock)
    if not spot:
        return pd.DataFrame(), {"error": "no live underlying price (market closed or no data)"}
    expirations, strikes = chain_params(ib, stock)
    code = today.strftime("%Y%m%d")
    if code not in expirations:
        return pd.DataFrame(), {"spot": spot, "error": f"no same-day expiry {code} listed"}
    picked = zero_dte_strikes(strikes, spot, band)
    candidates = [Option(symbol, code, k, r, "SMART", currency="USD", multiplier="100",
                         tradingClass=symbol)
                  for k in picked for r in ("C", "P")]  # fmt: skip
    contracts = []
    for i in range(0, len(candidates), 50):
        contracts += [c for c in ib.qualifyContracts(*candidates[i : i + 50]) if c and c.conId]
    captured = datetime.now(UTC).isoformat(timespec="seconds")
    rows = []
    for i in range(0, len(contracts), ZERO_CHUNK):
        batch = snapshot_rows(ib, contracts[i : i + ZERO_CHUNK], captured)
        rows += batch
        if i == 0 and all(r["bid"] is None and r["ask"] is None for r in batch):
            break  # no data at all (error 10197)
    df = pd.DataFrame(rows)
    if len(df):
        df["spot"] = spot
        df["source"] = "ibkr"
    meta = {"spot": spot, "expiry": code, "strikes": len(picked), "contracts": len(contracts),
            "quoted": _zero_quoted(df), "captured_utc": captured, "source": "ibkr"}  # fmt: skip
    return df, meta


def capture_zero_dte(
    day: date | None = None,
    slot: str | None = None,
    only: list[str] | None = None,
    ib=None,
    now: datetime | None = None,
) -> dict:
    """Snapshot today's expiry for the 0DTE underlyings into <slot>_<SYM>.parquet. No Yahoo
    fallback: a 15-minute-delayed quote is useless for a timed snapshot. A slot already
    captured is skipped unless it was thin (then a rerun replaces it only with more quotes)."""
    now = now or datetime.now(NY)
    day = day or now.date()
    slot = slot or slot_for(now)
    cfg = zero_dte_settings()
    names = only or list(cfg["underlyings"])
    out = zero_dte_dir(day.isoformat())
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    manifest["config"] = cfg
    metas = manifest.setdefault("slots", {}).setdefault(slot, {})
    own = ib is None
    no_ibkr = None
    if own:
        from horizon_trader.execution.ibkr import connect

        try:
            ib = connect(readonly=True, client_id=ZERO_CLIENT_ID)
        except Exception as exc:  # noqa: BLE001 - recorded per name, the job exits 1
            ib, no_ibkr = None, f"no IBKR connection ({exc!r})"
    try:
        if ib is not None:
            ib.reqMarketDataType(1)
        for sym in names:
            path = out / f"{slot}_{sym}.parquet"
            prev = metas.get(sym, {})
            if path.exists() and not _thin(prev):
                print(f"  {sym} {slot}: already captured")
                continue
            t0 = time.monotonic()
            df, meta = pd.DataFrame(), {"error": no_ibkr}
            if ib is not None:
                try:
                    df, meta = capture_zero_dte_one(ib, sym, day, cfg["band"])
                except Exception as exc:  # noqa: BLE001 - one bad name shouldn't stop the rest
                    df, meta = pd.DataFrame(), {"error": repr(exc)}
            if path.exists() and (meta.get("quoted") or 0) <= prev.get("quoted", 0):
                was = f"{prev.get('quoted')}/{prev.get('contracts')}"
                print(f"  {sym} {slot}: retry quoted {meta.get('quoted') or 0}, no more than "
                      f"the earlier {was}; keeping that")  # fmt: skip
                continue
            meta["seconds"] = round(time.monotonic() - t0, 1)
            meta["captured_et"] = datetime.now(NY).strftime("%H:%M:%S")
            if len(df) and meta.get("quoted"):
                df.to_parquet(path, index=False)
            metas[sym] = meta
            why = meta.get("error") or ""
            print(f"  {sym} {slot}: {meta.get('quoted', 0)}/{meta.get('contracts', 0)} quoted "
                  f"{why} ({meta['seconds']}s)", flush=True)  # fmt: skip
            manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    finally:
        if own and ib is not None:
            ib.disconnect()
    return manifest


def missing(manifest: dict) -> list[str]:
    """Underlyings with nothing stored today (a missed day can't be recovered later)."""
    names = manifest.get("underlyings", {})
    return sorted(sym for sym, meta in names.items() if not meta.get("quoted"))


def from_yahoo(manifest: dict) -> list[str]:
    """Underlyings stored from the Yahoo fallback (delayed, no greeks) instead of IBKR."""
    names = manifest.get("underlyings", {})
    return sorted(sym for sym, meta in names.items() if meta.get("source") == "yahoo")


def _thin(meta: dict) -> bool:
    n = meta.get("contracts") or 0
    return meta.get("source") == "ibkr" and n > 0 and (meta.get("quoted") or 0) < THIN * n


def thin(manifest: dict) -> list[str]:
    """IBKR captures that quoted under THIN of their contracts: a partial chain."""
    return sorted(sym for sym, meta in manifest.get("underlyings", {}).items() if _thin(meta))


def check(days: int = 20) -> pd.DataFrame:
    root = config.data_dir() / "ibkr" / "options"
    rows = []
    for d in sorted(root.glob("????-??-??"))[-days:]:
        path = d / "manifest.json"
        m = json.loads(path.read_text("utf-8")) if path.exists() else {}
        for sym, meta in m.get("underlyings", {}).items():
            rows.append({"date": d.name, "underlying": sym, "contracts": meta.get("contracts"),
                         "quoted": meta.get("quoted"), "error": meta.get("error", "")})  # fmt: skip
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("command", choices=["capture", "check", "zero_dte"])
    p.add_argument("--only", nargs="*", help="capture just these underlyings")
    p.add_argument("--slot", choices=["open", "close"], help="zero_dte: label (default by time)")
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if a.command == "check":
        df = check()
        print(df.to_string(index=False) if len(df) else "no snapshots yet")
        return
    from horizon_trader.config import require_ops

    if a.command == "zero_dte":
        require_ops("capture 0DTE option quotes")
        zero_dte_main(a.slot, a.only)
        return
    require_ops("capture option chains")
    now = datetime.now(NY)
    if now.weekday() >= 5 or not (9 * 60 + 35 <= now.hour * 60 + now.minute <= 16 * 60):
        print("warning: outside 9:35-16:00 ET on a weekday; quotes will be missing or stale")
    m = capture(only=a.only)
    lost, yahoo, partial = missing(m), from_yahoo(m), thin(m)
    ok = len(m["underlyings"]) - len(lost)
    print(f"{ok}/{len(m['underlyings'])} underlyings captured -> {out_dir(now.date().isoformat())}")
    if lost or yahoo or partial:
        # Exit 1 so the job alerts. A rerun before 16:00 ET skips names fully on IBKR and
        # retries IBKR for the Yahoo and partial ones.
        if yahoo:
            print(f"ERROR: IBKR had no data; Yahoo fallback (~15 min delayed, no greeks) for "
                  f"{', '.join(yahoo)}", flush=True)  # fmt: skip
        if partial:
            u = m["underlyings"]
            print(f"ERROR: IBKR quoted under {THIN:.0%} of the chain for "
                  + ", ".join(f"{s} {u[s]['quoted']}/{u[s]['contracts']}" for s in partial),
                  flush=True)  # fmt: skip
        if lost:
            print(f"ERROR: no chain stored at all for {', '.join(lost)}", flush=True)
        print("rerun before 16:00 ET: `uv run python -m horizon_trader.ops.jobs options_log`")
        raise SystemExit(1)


def zero_dte_main(slot: str | None, only: list[str] | None) -> None:
    now = datetime.now(NY)
    if now.weekday() >= 5 or not (9 * 60 + 30 <= now.hour * 60 + now.minute < 16 * 60):
        print("warning: outside 9:30-16:00 ET on a weekday; 0DTE quotes will be missing")
    slot = slot or slot_for(now)
    m = capture_zero_dte(slot=slot, only=only, now=now)
    metas = m["slots"][slot]
    lost = sorted(s for s, meta in metas.items() if not meta.get("quoted"))
    partial = sorted(s for s, meta in metas.items() if _thin(meta))
    ok = len(metas) - len(lost)
    where = zero_dte_dir(now.date().isoformat())
    print(f"{ok}/{len(metas)} 0DTE {slot} snapshots captured -> {where}")
    if lost or partial:
        if partial:
            names = ", ".join(partial)
            print(f"ERROR: IBKR quoted under {THIN:.0%} of the 0DTE chain for {names}", flush=True)
        if lost:
            why = "; ".join(f"{s}: {metas[s].get('error')}" for s in lost)
            print(f"ERROR: no 0DTE {slot} snapshot for {why}", flush=True)
        print("rerun now (the snapshot is time-specific): "
              "`uv run python -m horizon_trader.ops.jobs options_0dte`")  # fmt: skip
        raise SystemExit(1)


if __name__ == "__main__":
    main()
