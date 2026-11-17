"""Option-chain logger: expiry/strike selection and a capture against a fake IB."""

import json
from datetime import date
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
