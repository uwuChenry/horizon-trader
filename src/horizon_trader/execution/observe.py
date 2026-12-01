"""Read-only paper execution evidence, written as append-only timestamped JSONL.

python -m horizon_trader.execution.observe --seconds 20
python -m horizon_trader.execution.observe --session  # 09:24–16:05 New York
python -m horizon_trader.execution.observe --compact  # move quotes out of old JSONL logs
No order submission, cancellation, account reset, or ledger mutation occurs here.

Events (connections, scanner, orders, fills, errors) go to observations/<date>.jsonl, a few
thousand rows a day. Quotes, about 2.4M rows a day, go to Parquet: observations/quotes/<date>/
part files while the session runs (a crash loses at most one flush), merged into
observations/quotes/<date>.parquet at the end. Until 2026-11-12 quotes were written into the
JSONL too (about 1 GB a day, which stalled the dashboard); `--compact` splits those files.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import time
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from horizon_trader.config import data_dir

NY = "America/New_York"
CLIENT_ID = 34  # 31 is the journal's IBKR quotes; observe stays connected all session
QUOTE_SCHEMA = pa.schema(
    [
        ("observed_utc", pa.timestamp("us", tz="UTC")),
        ("run_id", pa.string()),
        ("symbol", pa.string()),
        ("api_update_time", pa.timestamp("us", tz="UTC")),
        ("exchange_quote_time", pa.string()),
        ("bid", pa.float64()),
        ("ask", pa.float64()),
        ("bid_size", pa.float64()),
        ("ask_size", pa.float64()),
        ("last", pa.float64()),
        ("market_data_type", pa.int64()),
        ("valid_two_sided", pa.bool_()),
        ("last_trade_time", pa.string()),
    ]
)


def clean(value):
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class EvidenceLog:
    def __init__(self, root: Path | None = None):
        self.root = root or data_dir() / "live" / "observations"
        self.root.mkdir(parents=True, exist_ok=True)
        self.run_id = uuid.uuid4().hex

    def write(self, kind, **fields):
        now = pd.Timestamp.now(tz="UTC")
        path = self.root / f"{now.tz_convert(NY):%Y-%m-%d}.jsonl"
        row = clean(dict(observed_utc=now, run_id=self.run_id, kind=kind, **fields))
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, allow_nan=False) + "\n")


def quote_table(rows: list[dict]) -> pa.Table:
    """Quote rows (as `clean` writes them: ISO strings, None for NaN) -> a QUOTE_SCHEMA table."""
    df = pd.DataFrame(rows, columns=QUOTE_SCHEMA.names)
    for col in ("observed_utc", "api_update_time"):
        df[col] = pd.to_datetime(df[col], utc=True, format="ISO8601", errors="coerce")
    for col in ("exchange_quote_time", "last_trade_time"):
        df[col] = df[col].map(lambda v: None if v is None or v != v else str(v)).astype(object)
    df["valid_two_sided"] = df["valid_two_sided"].astype("boolean")
    return pa.Table.from_pandas(df, schema=QUOTE_SCHEMA, preserve_index=False)


def quote_day(stamp: str) -> str:
    """New York trading date (YYYY-MM-DD) of an ISO UTC timestamp."""
    return pd.Timestamp(stamp).tz_convert(NY).strftime("%Y-%m-%d")


class QuoteStore:
    """Buffers quote rows and writes them as Parquet part files under <root>/quotes/<date>/."""

    def __init__(self, root: Path, flush_rows: int = 20_000, flush_seconds: float = 60.0):
        self.root = root / "quotes"
        self.flush_rows, self.flush_seconds = flush_rows, flush_seconds
        self.rows: list[dict] = []
        self.written = 0
        self.last_flush = time.monotonic()

    def add(self, **fields) -> None:
        self.rows.append(clean(dict(observed_utc=pd.Timestamp.now(tz="UTC"), **fields)))
        if len(self.rows) >= self.flush_rows:
            self.flush()

    def maybe_flush(self) -> None:
        if time.monotonic() - self.last_flush >= self.flush_seconds:
            self.flush()

    def flush(self) -> None:
        self.last_flush = time.monotonic()
        if not self.rows:
            return
        folder = self.root / quote_day(self.rows[0]["observed_utc"])
        folder.mkdir(parents=True, exist_ok=True)
        stamp = pd.Timestamp.now(tz=NY).strftime("%H%M%S%f")
        pq.write_table(quote_table(self.rows), folder / f"part-{stamp}.parquet")
        self.written += len(self.rows)
        self.rows = []


def merge_quote_parts(root: Path) -> list[Path]:
    """Merge every quotes/<date>/part-*.parquet (plus an existing quotes/<date>.parquet) into
    quotes/<date>.parquet and remove the parts. Returns the merged files."""
    out = []
    for folder in sorted(p for p in (root / "quotes").glob("????-??-??") if p.is_dir()):
        parts = sorted(folder.glob("part-*.parquet"))
        target = folder.with_suffix(".parquet")
        tables = ([pq.read_table(target)] if target.exists() else []) + [
            pq.read_table(p) for p in parts
        ]
        if tables:
            tmp = target.with_suffix(".parquet.tmp")
            pq.write_table(pa.concat_tables(tables).cast(QUOTE_SCHEMA), tmp)
            os.replace(tmp, target)
            out.append(target)
        shutil.rmtree(folder)
    return out


def quote_rows(root: Path, day: str) -> int:
    """Quotes logged on `day` (merged file + any part files), from Parquet metadata only."""
    files = [root / "quotes" / f"{day}.parquet", *(root / "quotes" / day).glob("part-*.parquet")]
    return sum(pq.ParquetFile(f).metadata.num_rows for f in files if f.exists())


def _quote_row(line: str) -> dict | None:
    if '"kind": "quote"' not in line:
        return None
    try:
        row = json.loads(line)
    except ValueError:
        return None
    return row if isinstance(row, dict) and row.get("kind") == "quote" else None


def split_legacy(path: Path, chunk: int = 100_000) -> dict:
    """Move the quote rows of an old observations/<date>.jsonl into quotes/<date>.parquet and
    rewrite the JSONL with every other line unchanged (malformed lines are kept as events).
    Verifies the row counts before replacing anything; returns the counts."""
    root = path.parent
    target = root / "quotes" / f"{path.stem}.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_quotes = target.with_suffix(".parquet.legacy")
    tmp_events = path.with_suffix(".jsonl.tmp")
    total = quotes = events = 0
    buffer: list[dict] = []
    writer = None
    try:
        with (
            path.open(encoding="utf-8") as src,
            tmp_events.open("w", encoding="utf-8") as dst,
        ):
            for line in src:
                if not line.strip():
                    continue
                total += 1
                row = _quote_row(line)
                if row is not None:
                    buffer.append(row)
                    quotes += 1
                    if len(buffer) >= chunk:
                        writer = writer or pq.ParquetWriter(tmp_quotes, QUOTE_SCHEMA)
                        writer.write_table(quote_table(buffer))
                        buffer = []
                else:
                    dst.write(line if line.endswith("\n") else line + "\n")
                    events += 1
            if buffer:
                writer = writer or pq.ParquetWriter(tmp_quotes, QUOTE_SCHEMA)
                writer.write_table(quote_table(buffer))
        if writer is not None:
            writer.close()
            writer = None
        stored = pq.ParquetFile(tmp_quotes).metadata.num_rows if quotes else 0
        if stored != quotes or quotes + events != total:
            raise RuntimeError(f"{path.name}: counts differ ({stored} stored, {quotes} quotes)")
        if quotes:
            if target.exists():  # a session already wrote quotes for this day: keep both
                merged = pa.concat_tables([pq.read_table(target), pq.read_table(tmp_quotes)])
                pq.write_table(merged, tmp_quotes)
            os.replace(tmp_quotes, target)
        os.replace(tmp_events, path)
    finally:
        if writer is not None:
            writer.close()
        for leftover in (tmp_quotes, tmp_events):
            leftover.unlink(missing_ok=True)
    return {"file": path.name, "lines": total, "quotes": quotes, "events": events}


def compact(root: Path | None = None) -> list[dict]:
    """Split every JSONL log that still holds quotes, then merge leftover part files."""
    root = root or data_dir() / "live" / "observations"
    done = []
    for path in sorted(root.glob("*.jsonl")):
        with path.open(encoding="utf-8") as src:
            has_quotes = any(_quote_row(line) is not None for line in src)
        if has_quotes:
            done.append(split_legacy(path))
    merge_quote_parts(root)
    return done


def order_record(trade):
    order, status = trade.order, trade.orderStatus
    return dict(
        symbol=trade.contract.symbol,
        order_id=order.orderId,
        permanent_id=order.permId,
        strategy=order.orderRef,
        action=order.action,
        quantity=order.totalQuantity,
        order_type=order.orderType,
        limit=order.lmtPrice,
        stop=order.auxPrice,
        status=status.status,
        filled=status.filled,
        remaining=status.remaining,
        average_fill=status.avgFillPrice,
    )


def fill_record(fill):
    ex = fill.execution
    return dict(
        symbol=fill.contract.symbol,
        execution_id=ex.execId,
        order_id=ex.orderId,
        permanent_id=ex.permId,
        strategy=ex.orderRef,
        source_time=ex.time,
        side=ex.side,
        shares=ex.shares,
        price=ex.price,
        exchange=ex.exchange,
    )


def candidate_decisions(ib, contracts, symbols, log):
    """Observe ORB decisions at four virtual sizes; never submits an order."""
    from horizon_trader.intraday import features, orb_live

    now = pd.Timestamp.now(tz=NY)
    history = orb_live.history(now.date())
    history_end = pd.Timestamp(history.attrs["history_ends"])
    # Business-day check fails closed around holidays; logs permit later audit.
    expected = now.tz_localize(None).normalize() - pd.offsets.BDay(1)
    if history_end != expected:
        log.write(
            "decision_unavailable",
            reason="stale_or_holiday_history",
            history_end=history_end,
            expected_previous_weekday=expected,
        )
        return
    chosen = [contracts[s] for s in symbols if s in contracts]
    bars = orb_live.fetch_or_bars(ib, chosen)
    if bars.empty:
        log.write("decision_unavailable", reason="missing_opening_bars")
        return
    ranges = features.opening_range(bars, now.date(), 5)
    candidates = orb_live.pick(history, ranges)
    log.write(
        "candidates",
        history_end=history_end,
        rows=candidates.reset_index().head(10).to_dict("records"),
    )
    for capital in (5000, 10000, 15000, 20000):
        for allocation, weight in (("frozen", 0.20332137002741696), ("reduced", 0.25)):
            plan = (
                None
                if candidates.empty
                else orb_live.plan_trade(candidates.iloc[0], capital * weight)
            )
            log.write(
                "decision",
                strategy="orb",
                allocation=allocation,
                starting_capital=capital,
                plan=asdict(plan) if plan else None,
                submitted=False,
                note="Unfunded intent only; shared buying power not approved; no order sent",
            )


def capture(seconds=20.0, session=False):
    from ib_async import ExecutionFilter, Stock

    from horizon_trader.execution import ibkr
    from horizon_trader.execution.ibkr import connect
    from horizon_trader.intraday.scanner_log import run_scan

    log = EvidenceLog()
    store = QuoteStore(log.root)
    log.write("start", readonly=True, requested_seconds=seconds, session=session)
    try:
        ib = connect(readonly=True, client_id=CLIENT_ID)
    except Exception as exc:
        log.write("connection_failed", error=type(exc).__name__, detail=str(exc))
        raise
    contracts = {}
    try:
        accounts = ib.managedAccounts()
        if not accounts or any(not a.startswith("DU") for a in accounts):
            raise RuntimeError("Observer requires only DU paper accounts")
        log.write("connected", paper_accounts=len(accounts), note="Account identifiers omitted")
        ib.RequestTimeout = 20

        def status(trade):
            log.write("order_status", **order_record(trade))

        def execution(trade, fill):
            log.write("execution", **fill_record(fill))

        def commission(trade, fill, report):
            log.write(
                "commission",
                execution_id=report.execId,
                commission=report.commission,
                currency=report.currency,
                realized_pnl=report.realizedPNL,
            )

        def error(req_id, code, message, contract=None):
            log.write(
                "api_error",
                request_id=req_id,
                code=code,
                message=message,
                symbol=getattr(contract, "symbol", None),
            )
            if code == ibkr.MARKET_DATA_IN_USE:  # once a day across jobs (marker file)
                ibkr.alert_market_data_in_use("observer (09:24 subscriptions)")

        def quotes(tickers):
            for ticker in tickers:
                valid = (
                    math.isfinite(ticker.bid)
                    and math.isfinite(ticker.ask)
                    and ticker.bid > 0
                    and ticker.ask >= ticker.bid
                )
                store.add(
                    run_id=log.run_id,
                    symbol=ticker.contract.symbol,
                    api_update_time=ticker.time,
                    exchange_quote_time=None,
                    bid=ticker.bid,
                    ask=ticker.ask,
                    bid_size=ticker.bidSize,
                    ask_size=ticker.askSize,
                    last=ticker.last,
                    market_data_type=ticker.marketDataType,
                    valid_two_sided=valid,
                    last_trade_time=getattr(ticker, "rtTime", None),
                )

        ib.orderStatusEvent += status
        ib.openOrderEvent += status
        ib.execDetailsEvent += execution
        ib.commissionReportEvent += commission
        ib.errorEvent += error
        ib.pendingTickersEvent += quotes
        for value in ib.accountSummary():
            if value.tag in {
                "NetLiquidation",
                "TotalCashValue",
                "BuyingPower",
                "AvailableFunds",
                "InitMarginReq",
                "MaintMarginReq",
                "DayTradesRemaining",
                "AccountType",
            }:
                log.write("account", tag=value.tag, value=value.value, currency=value.currency)
        for position in ib.positions():
            log.write(
                "position",
                symbol=position.contract.symbol,
                quantity=position.position,
                average_cost=position.avgCost,
            )
        for trade in ib.reqAllOpenOrders():
            log.write("open_order_snapshot", **order_record(trade))
        for account in accounts:
            for fill in ib.reqExecutions(ExecutionFilter(acctCode=account)):
                log.write("execution_snapshot", **fill_record(fill))
                report = fill.commissionReport
                log.write(
                    "commission_snapshot",
                    execution_id=report.execId,
                    commission=report.commission,
                    currency=report.currency,
                )

        def subscribe(symbols):
            fresh = [s for s in symbols if s not in contracts][: max(0, 60 - len(contracts))]
            if fresh:
                for contract in ib.qualifyContracts(*[Stock(s, "SMART", "USD") for s in fresh]):
                    contracts[contract.symbol] = contract
                    ib.reqMktData(contract, "", False, False)
                log.write("subscriptions", symbols=list(contracts))

        subscribe(["SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ", "DBC", "TLT", "IEF", "GLD"])
        started = time.monotonic()
        scanned = set()
        last_heartbeat = 0.0
        last_snapshot = time.monotonic()
        while True:
            now = pd.Timestamp.now(tz=NY)
            if session:
                if now.weekday() >= 5 or now.strftime("%H:%M") >= "16:05":
                    break
                for clock in ("09:25", "09:35"):
                    if clock <= now.strftime("%H:%M") < "09:37" and clock not in scanned:
                        scanned.add(clock)
                        try:
                            symbols = run_scan(ib, "SCAN_stVolumeVsAvg5min_DESC", "CORP")
                            log.write("scanner", scheduled=clock, symbols=symbols)
                            subscribe(symbols)
                            if clock == "09:35":
                                candidate_decisions(ib, contracts, symbols, log)
                        except Exception as exc:
                            log.write("scanner_failed", scheduled=clock, error=str(exc))
            elif time.monotonic() - started >= seconds:
                break
            if not ib.isConnected():
                raise ConnectionError("IBKR disconnected; collector must be restarted")
            store.maybe_flush()
            if time.monotonic() - last_heartbeat >= 60:
                log.write("heartbeat", subscriptions=len(contracts), connected=ib.isConnected())
                last_heartbeat = time.monotonic()
            if time.monotonic() - last_snapshot >= 60:
                # Client 34 need not be the account's master API client. Read-only
                # snapshots cover orders/executions from other clients too; their
                # observation timestamps have up to one minute of polling delay.
                for trade in ib.reqAllOpenOrders():
                    log.write("open_order_snapshot", **order_record(trade))
                for trade in ib.reqCompletedOrders(apiOnly=False):
                    log.write("completed_order_snapshot", **order_record(trade))
                for account in accounts:
                    for fill in ib.reqExecutions(ExecutionFilter(acctCode=account)):
                        log.write("execution_snapshot", **fill_record(fill))
                        report = fill.commissionReport
                        log.write(
                            "commission_snapshot",
                            execution_id=report.execId,
                            commission=report.commission,
                            currency=report.currency,
                        )
                last_snapshot = time.monotonic()
            ib.sleep(1)
    finally:
        for contract in contracts.values():
            ib.cancelMktData(contract)
        ib.disconnect()
        try:  # never let the quote files mask the session's own outcome
            store.flush()
            merge_quote_parts(log.root)
            log.write("quotes_saved", rows=store.written)
        except Exception as exc:
            log.write("quotes_save_failed", error=f"{type(exc).__name__}: {exc}")
        log.write("end")
    print(f"Read-only observations saved under {log.root}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--session", action="store_true")
    parser.add_argument(
        "--compact",
        action="store_true",
        help="move quotes out of old JSONL logs into Parquet, merge leftover part files, exit",
    )
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    from horizon_trader.config import require_ops

    require_ops("write IBKR observations")
    if args.compact:
        for row in compact():
            print(
                f"{row['file']}: {row['quotes']:,} quotes -> Parquet, {row['events']:,} events kept"
            )
        return
    capture(args.seconds, args.session)


if __name__ == "__main__":
    main()
