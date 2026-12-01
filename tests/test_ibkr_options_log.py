"""Option-chain logger: expiry/strike selection and a capture against a fake IB."""

import json
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd

from horizon_trader.datasources import ibkr_options_log as L


def test_select_expiries_weeklies_then_monthlies():
    exp = ["20261105", "20261106", "20261109", "20261113", "20261120", "20261127", "20261204",
           "20261218", "20270115", "20270122"]  # fmt: skip
    got = L.select_expiries(exp, date(2026, 11, 5), weeklies=4, monthlies=2)
    assert got == ["20261106", "20261109", "20261113", "20261120", "20261218", "20270115"]
    assert L.is_monthly(date(2026, 11, 20)) and not L.is_monthly(date(2026, 11, 27))


def test_select_strikes_dense_near_spot_sparse_out_to_band():
    strikes = [float(k) for k in range(50, 151)]  # $1 strikes
    got = L.select_strikes(strikes, 100.0, band=0.15, step=0.05, dense=0.025)
    assert got == [85, 90, 95, 98, 99, 100, 101, 102, 105, 110, 115]
    assert L.select_strikes([500.0], 100.0, 0.15, 0.01, 0.03) == []


class Tick(SimpleNamespace):
    def marketPrice(self):
        return self.last


class FakeIB:
    """A $1-strike chain on SPY at 100; 3 days of expiries; strike 99 doesn't list for 1113."""

    def __init__(self):
        self.lines, self.max_lines, self.types = 0, 0, []

    def reqMarketDataType(self, t):
        self.types.append(t)

    def qualifyContracts(self, *cs):
        out = []
        for i, c in enumerate(cs):
            if getattr(c, "strike", None) == 99 and c.lastTradeDateOrContractMonth == "20261113":
                out.append(None)
                continue
            c.conId = 100 + i
            c.localSymbol = f"{c.symbol} {getattr(c, 'strike', '')}"
            out.append(c)
        return out

    def reqSecDefOptParams(self, sym, fut, typ, con_id):
        return [SimpleNamespace(exchange="SMART", tradingClass=sym,
                                expirations={"20261106", "20261113", "20261120"},
                                strikes={float(k) for k in range(80, 121)})]  # fmt: skip

    def reqMktData(self, c, ticks, snap, reg):
        self.lines += 1
        self.max_lines = max(self.max_lines, self.lines)
        if c.secType == "STK":
            return Tick(contract=c, last=100.0)
        greeks = SimpleNamespace(impliedVol=0.2, delta=0.5 if c.right == "C" else -0.5,
                                 gamma=0.01, vega=0.1, theta=-0.05, undPrice=100.0)  # fmt: skip
        return Tick(contract=c, bid=1.0, ask=1.1, bidSize=10, askSize=12, last=1.05,
                    volume=5, callOpenInterest=100, putOpenInterest=200, modelGreeks=greeks,
                    marketDataType=1)  # fmt: skip

    def cancelMktData(self, c):
        self.lines -= 1

    def sleep(self, s):
        pass


def test_capture_writes_parquet_manifest_and_releases_lines(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(L, "settings", lambda: {"underlyings": ["SPY"], "weeklies": 2,
                                                "monthlies": 1, "band": 0.02,
                                                "grid_step": 0.01, "dense_band": 0.01})  # fmt: skip
    book = tmp_path / "journal"
    book.mkdir()
    (book / "book.json").write_text(
        json.dumps(
            {
                "positions": [
                    {"underlying": "QQQ", "status": "open"},
                    {"underlying": "IWM", "status": "closed"},
                ]
            }
        )
    )
    ib = FakeIB()
    m = L.capture(date(2026, 11, 5), ib=ib)
    assert set(m["underlyings"]) == {"SPY", "QQQ"}  # journal's open position added
    assert ib.types == [1] and ib.lines == 0 and ib.max_lines <= L.CHUNK
    df = pd.read_parquet(tmp_path / "ibkr" / "options" / "2026-11-05" / "SPY.parquet")
    # expiries 1106, 1113 (weeklies) + 1120 (monthly); strikes 98-102; 99 missing on 1113
    assert sorted(df["expiry"].unique()) == ["20261106", "20261113", "20261120"]
    assert len(df) == 3 * 5 * 2 - 2
    put = df[df["right"] == "P"].iloc[0]
    assert put["open_interest"] == 200 and put["delta"] == -0.5 and put["spot"] == 100.0
    assert m["underlyings"]["SPY"]["quoted"] == len(df)
    again = L.capture(date(2026, 11, 5), ib=FakeIB())  # already captured: skipped, kept
    assert again["underlyings"]["SPY"]["quoted"] == len(df)
    assert sorted(L.check()["underlying"]) == ["QQQ", "SPY"]


def test_missing_lists_underlyings_with_nothing_quoted():
    m = {
        "underlyings": {
            "SPY": {"quoted": 700},
            "QQQ": {"error": "no live underlying price (market closed or no data)"},
            "TSLA": {"quoted": 0, "contracts": 336},
        }
    }
    assert L.missing(m) == ["QQQ", "TSLA"]
    assert L.missing({"underlyings": {"SPY": {"quoted": 1}}}) == []


class NoDataIB(FakeIB):
    """Connected, but no quotes: what IBKR does during error 10197 (or a dead data farm)."""

    def reqMktData(self, c, ticks, snap, reg):
        self.lines += 1
        return Tick(contract=c, last=None, close=None)


class FakeYahooTicker:
    options = ("2026-11-06", "2026-11-13", "2026-11-20", "2026-12-18")
    fast_info = {"last_price": 100.0}

    def option_chain(self, e):
        strikes = [float(k) for k in range(80, 121)]

        def side(right):
            df = pd.DataFrame({
                "contractSymbol": [f"SPY{e}{right}{k:g}" for k in strikes], "strike": strikes,
                "lastPrice": 1.05, "bid": 1.0, "ask": 1.1, "volume": float("nan"),
                "openInterest": 100.0, "impliedVolatility": 0.2,
                "lastTradeDate": pd.Timestamp("2026-11-05 20:10", tz="UTC"),
            })  # fmt: skip
            if right == "C" and e == "2026-11-20":  # no quote at all: Yahoo shows 0/0
                df.loc[df["strike"] == 102, ["bid", "ask"]] = 0.0
            return df

        return SimpleNamespace(calls=side("C"), puts=side("P"))


FAKE_YF = SimpleNamespace(Ticker=lambda s: FakeYahooTicker())
CFG = {"underlyings": ["SPY"], "weeklies": 2, "monthlies": 1, "band": 0.02, "grid_step": 0.01,
       "dense_band": 0.01}  # fmt: skip


def fake_yahoo(sym, day, cfg):
    return L.yahoo_capture(sym, day, cfg, yf=FAKE_YF)


def test_yahoo_capture_same_grid_tagged_and_without_greeks():
    df, meta = L.yahoo_capture("SPY", date(2026, 11, 5), CFG, yf=FAKE_YF)
    assert sorted(df["expiry"].unique()) == ["20261106", "20261113", "20261120"]
    assert sorted(df["strike"].unique()) == [98, 99, 100, 101, 102]
    assert len(df) == 3 * 5 * 2 and meta["quoted"] == len(df) - 1  # the 0/0 row
    assert (df["source"] == "yahoo").all() and df["delta"].isna().all()
    assert df["volume"].isna().all() and (df["spot"] == 100.0).all()
    assert meta["source"] == "yahoo" and meta["expiries"] == ["20261106", "20261113", "20261120"]


def test_capture_falls_back_to_yahoo_and_a_rerun_upgrades_to_ibkr(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(L, "settings", lambda: CFG)
    monkeypatch.setattr(L, "WAIT", 0.0)
    day = date(2026, 11, 5)
    path = tmp_path / "ibkr" / "options" / "2026-11-05" / "SPY.parquet"

    m = L.capture(day, ib=NoDataIB(), yahoo=fake_yahoo)
    spy = m["underlyings"]["SPY"]
    assert spy["source"] == "yahoo" and "no live underlying price" in spy["ibkr_error"]
    assert (pd.read_parquet(path)["source"] == "yahoo").all()
    assert L.from_yahoo(m) == ["SPY"] and L.missing(m) == []

    def must_not_call(*a):
        raise AssertionError("Yahoo capture already stored; keep it")

    m = L.capture(day, ib=NoDataIB(), yahoo=must_not_call)  # IBKR still dark: keep Yahoo
    assert m["underlyings"]["SPY"]["source"] == "yahoo"

    m = L.capture(day, ib=FakeIB(), yahoo=must_not_call)  # IBKR back: replace with IBKR
    assert m["underlyings"]["SPY"]["source"] == "ibkr" and L.from_yahoo(m) == []
    assert (pd.read_parquet(path)["source"] == "ibkr").all()
    L.capture(day, ib=NoDataIB(), yahoo=must_not_call)  # IBKR capture is final
    assert (pd.read_parquet(path)["source"] == "ibkr").all()


def test_capture_reports_missing_when_yahoo_fails_too(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(L, "settings", lambda: CFG)
    monkeypatch.setattr(L, "WAIT", 0.0)

    def broken(*a):
        raise RuntimeError("rate limited")

    m = L.capture(date(2026, 11, 5), ib=NoDataIB(), yahoo=broken)
    assert L.missing(m) == ["SPY"] and "rate limited" in m["underlyings"]["SPY"]["yahoo_error"]
    assert not (tmp_path / "ibkr" / "options" / "2026-11-05" / "SPY.parquet").exists()


class Clock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t


class LateIB(FakeIB):
    """Option quotes arrive `delay(n)` seconds after the n-th option request (None = never),
    on a fake clock that `sleep` advances: how IBKR answers once ib_async throttles requests."""

    def __init__(self, clock, delay):
        super().__init__()
        self.clock, self.delay, self.pending, self.option_reqs = clock, delay, [], 0

    def reqMktData(self, c, ticks, snap, reg):
        full = super().reqMktData(c, ticks, snap, reg)
        if c.secType == "STK":
            return full
        wait = self.delay(self.option_reqs)
        self.option_reqs += 1
        blank = Tick(contract=c, bid=float("nan"), ask=float("nan"), bidSize=None, askSize=None,
                     last=None, volume=None, callOpenInterest=None, putOpenInterest=None,
                     modelGreeks=None, marketDataType=1)  # fmt: skip
        if wait is not None:
            self.pending.append((self.clock.t + wait, blank, vars(full)))
        return blank

    def sleep(self, s):
        self.clock.t += s
        for when, blank, full in self.pending:
            if self.clock.t >= when:
                vars(blank).update(full)


def options(n):
    from ib_async import Option

    return [Option("SPY", "20261127", 90.0 + i, "P", "SMART") for i in range(n)]


def test_snapshot_waits_past_slow_quotes_then_stops_when_complete(monkeypatch):
    # Quotes 4 s after the request: the old fixed 3 s wait stored all of them empty.
    clock = Clock()
    monkeypatch.setattr(L, "time", SimpleNamespace(monotonic=clock.monotonic))
    ib = LateIB(clock, lambda n: 4.0)
    rows = L.snapshot_rows(ib, options(10), "now")
    assert all(r["bid"] == 1.0 and r["iv"] == 0.2 for r in rows)
    assert 4.0 <= clock.t < 4.5 and ib.lines == 0  # stopped as soon as all arrived; released


def test_snapshot_stops_once_quotes_stop_arriving(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(L, "time", SimpleNamespace(monotonic=clock.monotonic))
    ib = LateIB(clock, lambda n: 1.0 if n % 2 else None)  # half never quote (no market)
    rows = L.snapshot_rows(ib, options(10), "now")
    assert sum(r["bid"] is not None for r in rows) == 5
    assert 1.0 + L.SETTLE <= clock.t < 1.0 + L.SETTLE + 0.5 < L.WAIT


def test_no_quotes_in_the_first_batch_skips_the_rest_and_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(L, "settings", lambda: CFG)
    monkeypatch.setattr(L, "CHUNK", 4)
    clock = Clock()
    monkeypatch.setattr(L, "time", SimpleNamespace(monotonic=clock.monotonic))
    ib = LateIB(clock, lambda n: None)  # underlying priced, options dark (error 10197)
    m = L.capture(date(2026, 11, 5), ib=ib, yahoo=fake_yahoo)
    assert ib.option_reqs == 4 and clock.t < 2 * L.WAIT  # one batch, not seven
    assert m["underlyings"]["SPY"]["source"] == "yahoo"


def test_partial_chain_alerts_and_a_rerun_replaces_it_only_with_more(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(L, "settings", lambda: CFG)
    clock = Clock()
    monkeypatch.setattr(L, "time", SimpleNamespace(monotonic=clock.monotonic))
    day = date(2026, 11, 5)
    path = tmp_path / "ibkr" / "options" / "2026-11-05" / "SPY.parquet"

    def partial():  # only the first 4 contracts quote: the pre-2026-11-23 symptom
        return LateIB(clock, lambda n: 0.5 if n < 4 else None)

    m = L.capture(day, ib=partial())
    assert m["underlyings"]["SPY"]["quoted"] == 4 and L.thin(m) == ["SPY"]
    assert L.missing(m) == []  # stored, but flagged
    m = L.capture(day, ib=partial())  # retried, no better: the earlier capture stays
    assert "keeping that" in capsys.readouterr().out and L.thin(m) == ["SPY"]
    m = L.capture(day, ib=FakeIB())  # full chain: replaces it
    assert L.thin(m) == [] and m["underlyings"]["SPY"]["quoted"] == len(pd.read_parquet(path))
    L.capture(day, ib=partial())
    assert "already captured" in capsys.readouterr().out
    assert L.thin({"underlyings": {"QQQ": {"source": "yahoo", "quoted": 1, "contracts": 9}}}) == []


# ---------- 0DTE snapshot ----------


def test_zero_dte_strikes_and_slot():
    strikes = [float(k) for k in range(90, 111)]
    assert L.zero_dte_strikes(strikes, 100.0, 0.03) == [97, 98, 99, 100, 101, 102, 103]
    assert L.slot_for(datetime(2026, 11, 6, 9, 40, tzinfo=L.NY)) == "open"
    assert L.slot_for(datetime(2026, 11, 6, 15, 50, tzinfo=L.NY)) == "close"


def _zero_settings(monkeypatch, tmp_path, band=0.02):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(L, "settings", lambda: {"zero_dte": {"underlyings": ["SPY"], "band": band}})


def test_zero_dte_captures_todays_expiry_per_slot(tmp_path, monkeypatch):
    _zero_settings(monkeypatch, tmp_path)
    ib = FakeIB()
    day = date(2026, 11, 6)  # FakeIB lists 20261106
    m = L.capture_zero_dte(day, slot="open", ib=ib)
    assert ib.types == [1] and ib.lines == 0 and ib.max_lines <= L.ZERO_CHUNK
    folder = tmp_path / "ibkr" / "options" / "0dte" / "2026-11-06"
    df = pd.read_parquet(folder / "open_SPY.parquet")
    assert set(df["expiry"]) == {"20261106"} and sorted(df["strike"].unique()) == [
        98,
        99,
        100,
        101,
        102,
    ]
    assert len(df) == 10 and m["slots"]["open"]["SPY"]["quoted"] == 10
    # the daily chain check doesn't mistake the 0dte folder for a day
    assert L.check().empty
    # a second slot the same day goes to its own file; a rerun of a done slot is skipped
    m = L.capture_zero_dte(day, slot="close", ib=FakeIB())
    assert (folder / "close_SPY.parquet").exists() and set(m["slots"]) == {"open", "close"}
    again = L.capture_zero_dte(day, slot="open", ib=NoDataIB())
    assert again["slots"]["open"]["SPY"]["quoted"] == 10


def test_zero_dte_without_a_same_day_expiry_records_an_error(tmp_path, monkeypatch):
    _zero_settings(monkeypatch, tmp_path)
    m = L.capture_zero_dte(date(2026, 11, 5), slot="open", ib=FakeIB())  # no 20261105 listed
    meta = m["slots"]["open"]["SPY"]
    assert "no same-day expiry 20261105" in meta["error"] and not meta.get("quoted")
    assert not (tmp_path / "ibkr" / "options" / "0dte" / "2026-11-05" / "open_SPY.parquet").exists()


def test_zero_dte_counts_asks_without_bids_as_quoted():
    df = pd.DataFrame({"bid": [None, 0.05, None], "ask": [0.01, 0.06, None]})
    assert L._zero_quoted(df) == 2


def test_zero_dte_main_exits_1_when_a_snapshot_is_missing(tmp_path, monkeypatch, capsys):
    _zero_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(
        L,
        "capture_zero_dte",
        lambda **k: {
            "slots": {
                "open": {
                    "SPY": {"error": "no IBKR connection"},
                    "QQQ": {"quoted": 90, "contracts": 100},
                }
            }
        },
    )
    try:
        L.zero_dte_main("open", None)
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("expected exit 1")
    out = capsys.readouterr().out
    assert "1/2 0DTE open snapshots" in out and "SPY: no IBKR connection" in out
