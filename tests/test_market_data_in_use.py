"""Error 10197 (a live IBKR login holds the paper account's shared market data): the probe,
the once-a-day alert, and ORB skipping the day cleanly instead of crashing."""

from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest
from eventkit import Event

from horizon_trader.execution import ibkr
from horizon_trader.intraday import orb_live, scanner_log

DAY = date(2026, 11, 16)


class ProbeIB:
    def __init__(self, code=None, stuck=False, priced=True):
        self.errorEvent = Event("errorEvent")
        self.code, self.stuck, self.priced, self.cancelled = code, stuck, priced, False

    def qualifyContracts(self, *cs):
        if self.stuck:
            raise TimeoutError()
        return list(cs)

    def reqMktData(self, c, *a):
        if self.code:
            self.errorEvent.emit(7, self.code, "No market data during competing live session", c)
        nan = float("nan")
        if self.priced and self.code != ibkr.MARKET_DATA_IN_USE:
            return SimpleNamespace(bid=600.0, ask=600.02, last=600.01)
        return SimpleNamespace(bid=nan, ask=nan, last=-1.0)

    def sleep(self, s):
        pass

    def cancelMktData(self, c):
        self.cancelled = True


@pytest.fixture(autouse=True)
def no_real_markers(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))


def test_market_data_blocked_on_10197_or_no_price():
    blocked = ProbeIB(code=10197)
    assert "10197" in ibkr.market_data_blocked(blocked, wait=1.0, today=DAY) and blocked.cancelled
    assert ibkr.market_data_blocked(ProbeIB(code=2104), wait=0.05, today=DAY) == ""  # farm OK
    assert ibkr.market_data_blocked(ProbeIB(), wait=0.05, today=DAY) == ""  # quotes flowing
    # 10197 comes only in IBKR's periodic sweeps, so a silent subscription counts as blocked.
    silent = ibkr.market_data_blocked(ProbeIB(priced=False), wait=0.05, today=DAY)
    assert silent.startswith("no SPY price")
    stuck = ProbeIB(stuck=True)
    assert ibkr.market_data_blocked(stuck, wait=0.05, today=DAY) == ""  # caller re-raises
    later = ProbeIB(code=10197)
    ibkr.market_data_blocked(later, wait=0.05, today=DAY)
    assert len(later.errorEvent) == 0  # handler removed


def test_marker_from_another_job_counts_without_probing(tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / f"{DAY}-ibkr-10197.alerted").write_text("09:24:18 observer\n")
    probe = ProbeIB()  # quotes would flow, but the observer already saw 10197 this morning
    assert "already seen today" in ibkr.market_data_blocked(probe, wait=0.05, today=DAY)
    assert not probe.cancelled  # no IBKR request made
    assert ibkr.market_data_blocked(probe, wait=0.05, today=date(2026, 11, 17)) == ""


def test_alert_once_per_day_across_jobs(tmp_path):
    sent = []

    def send(title, body, level):
        sent.append((title, body, level))

    assert ibkr.alert_market_data_in_use("observer", send=send, today=DAY)
    assert not ibkr.alert_market_data_in_use("ORB scanner", send=send, today=DAY)
    assert len(sent) == 1 and sent[0][2] == "urgent" and "observer" in sent[0][1]
    assert (tmp_path / "logs" / "2026-11-16-ibkr-10197.alerted").exists()
    assert ibkr.alert_market_data_in_use("observer", send=send, today=date(2026, 11, 17))

    def no_channel(*a):
        raise SystemExit("no alert channel")

    assert ibkr.alert_market_data_in_use("x", send=no_channel, today=date(2026, 11, 18))


def _scan(monkeypatch, blocked: str, results=()):
    """run_scan times out, or returns each item of `results` in turn (an exception raises)."""
    calls = []
    queue = list(results)

    def scan(*a, **k):
        calls.append(a)
        got = queue.pop(0) if queue else TimeoutError()
        if isinstance(got, Exception):
            raise got
        return got

    alerts = []
    monkeypatch.setattr(orb_live, "_wait_until", lambda *a: None)
    monkeypatch.setattr(scanner_log, "run_scan", scan)
    monkeypatch.setattr(ibkr, "market_data_blocked", lambda ib: blocked)
    monkeypatch.setattr(ibkr, "alert_market_data_in_use", lambda where: alerts.append(where))
    return calls, alerts


def test_orb_skips_cleanly_when_a_live_login_holds_the_data(monkeypatch):
    calls, alerts = _scan(monkeypatch, blocked="no SPY price in 6 s")
    log = {}
    got = orb_live.scan_and_plan(SimpleNamespace(), DAY, None, 5_000.0, log)
    assert got == (None, None) and len(calls) == 1  # no retry when the data is taken
    assert log["decision"].startswith("skipped:") and "10197" in log["decision"]
    assert "no SPY price" in log["decision"]
    assert alerts == ["ORB scanner (09:35; no SPY price in 6 s)"]


def test_orb_scanner_timeout_without_10197_retries_once_then_skips_with_alert(monkeypatch):
    # 2026-11-25: scanner + history farm hung with quotes flowing; a raise crashed both runners
    calls, alerts = _scan(monkeypatch, blocked="")
    urgent = []
    monkeypatch.setattr(orb_live, "alert", lambda title, body="": urgent.append(title))
    log = {}
    assert orb_live.scan_and_plan(SimpleNamespace(), DAY, None, 5_000.0, log) == (None, None)
    assert len(calls) == 2 and alerts == []  # not a 10197 alert
    assert log["decision"].startswith("skipped:") and "scanner" in log["decision"]
    assert len(urgent) == 1 and "ORB skipped" in urgent[0]


def test_orb_scanner_retry_that_answers_carries_on(monkeypatch):
    calls, alerts = _scan(monkeypatch, blocked="", results=[TimeoutError(), ["AAA"]])
    monkeypatch.setattr(orb_live, "fetch_or_bars", lambda ib, contracts: None)
    monkeypatch.setattr(orb_live.F, "opening_range", lambda bars, day, minutes: pd.DataFrame())
    monkeypatch.setattr(orb_live, "pick", lambda feats, ors: pd.DataFrame())
    ib = SimpleNamespace(qualifyContracts=lambda *cs: list(cs))
    log = {}
    assert orb_live.scan_and_plan(ib, DAY, None, 5_000.0, log) == (None, None)
    assert len(calls) == 2 and alerts == []
    assert log["scanner"]["symbols"] == ["AAA"] and log["decision"] == "no candidate"
