"""Observer quotes live in Parquet, not in the event JSONL (1 GB a day stalled the dashboard)."""

import json

import pandas as pd
import pyarrow.parquet as pq

from horizon_trader.execution import observe as O

QUOTE = {
    "kind": "quote", "symbol": "SPY", "api_update_time": "2026-11-12T14:24:11.763713+00:00",
    "exchange_quote_time": None, "bid": 753.81, "ask": 753.86, "bid_size": 80.0,
    "ask_size": 1960.0, "last": 753.86, "market_data_type": 1, "valid_two_sided": True,
    "last_trade_time": None,
}  # fmt: skip


def legacy_line(i: int, **over) -> str:
    row = {"observed_utc": f"2026-11-12T14:24:{i:02d}.000000+00:00", "run_id": "r1", **QUOTE}
    return json.dumps(row | over) + "\n"


def test_quote_store_writes_parts_and_merges_one_file_per_day(tmp_path):
    store = O.QuoteStore(tmp_path, flush_rows=2)
    for px in (1.0, 2.0, 3.0):  # two rows flush on their own, the third on flush()
        store.add(run_id="r", symbol="SPY", api_update_time=pd.Timestamp.now(tz="UTC"),
                  bid=px, ask=float("nan"), valid_two_sided=False)  # fmt: skip
    store.flush()
    day = O.quote_day(pd.Timestamp.now(tz="UTC").isoformat())
    assert len(list((tmp_path / "quotes" / day).glob("part-*.parquet"))) == 2
    assert O.quote_rows(tmp_path, day) == 3
    (merged,) = O.merge_quote_parts(tmp_path)
    t = pq.read_table(merged).to_pandas()
    assert merged.name == f"{day}.parquet" and not (tmp_path / "quotes" / day).exists()
    assert t["bid"].tolist() == [1.0, 2.0, 3.0] and t["ask"].isna().all()
    assert str(t["observed_utc"].dt.tz) == "UTC" and store.written == 3
    assert O.quote_rows(tmp_path, day) == 3


def test_split_legacy_moves_quotes_and_keeps_every_other_line(tmp_path):
    log = tmp_path / "2026-11-12.jsonl"
    events = [
        json.dumps({"observed_utc": "2026-11-12T14:24:10+00:00", "kind": "start"}) + "\n",
        json.dumps({"observed_utc": "2026-11-12T14:24:10+00:00", "kind": "connected"}) + "\n",
        '{"kind": "quote", broken json\n',  # malformed: kept verbatim as an event
    ]
    lines = [events[0], legacy_line(1), events[1], legacy_line(2, bid=None), "\n", events[2]]
    log.write_text("".join(lines), encoding="utf-8")
    out = O.split_legacy(log, chunk=1)
    assert out == {"file": log.name, "lines": 5, "quotes": 2, "events": 3}
    assert log.read_text(encoding="utf-8") == "".join(events)
    q = pq.read_table(tmp_path / "quotes" / "2026-11-12.parquet").to_pandas()
    assert q["bid"].isna().tolist() == [False, True] and q["run_id"].tolist() == ["r1", "r1"]
    assert not list(tmp_path.glob("*.tmp")) and not list((tmp_path / "quotes").glob("*.legacy"))
    assert O.compact(tmp_path) == []  # nothing left to split


def test_compact_merges_legacy_quotes_with_a_session_file(tmp_path):
    (tmp_path / "2026-11-12.jsonl").write_text(legacy_line(1), encoding="utf-8")
    store = O.QuoteStore(tmp_path)
    store.rows = [{"observed_utc": "2026-11-12T15:00:00+00:00", "run_id": "r2", **QUOTE}]
    store.flush()
    O.merge_quote_parts(tmp_path)
    (row,) = O.compact(tmp_path)
    assert row["quotes"] == 1 and O.quote_rows(tmp_path, "2026-11-12") == 2


def test_health_observations_count_events_and_parquet_quotes(tmp_path, monkeypatch):
    from horizon_trader.ops import health

    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    root = tmp_path / "live" / "observations"
    root.mkdir(parents=True)
    log = root / "2026-11-12.jsonl"
    connected = {"observed_utc": "2026-11-12T14:24:10+00:00", "kind": "connected"}
    log.write_text(json.dumps(connected) + "\n" + legacy_line(1), encoding="utf-8")
    store = O.QuoteStore(root)
    store.rows = [{"observed_utc": "2026-11-12T15:00:00+00:00", "run_id": "r", **QUOTE}] * 3
    store.flush()
    (day,) = health.observations()["days"]
    assert day == {"date": "2026-11-12", "kinds": {"connected": 1, "quote": 4}}
    assert health.observations()["last_connection"]["kind"] == "connected"
    with log.open("a", encoding="utf-8") as f:  # a changed file is re-read, not cached
        f.write(json.dumps({"kind": "connection_failed"}) + "\n")
    out = health.observations()
    assert out["days"][0]["kinds"]["connection_failed"] == 1
    assert out["last_connection"]["kind"] == "connection_failed"
