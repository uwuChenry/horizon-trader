"""Error 10197 (a live IBKR login holds the paper account's shared market data): the probe,
the once-a-day alert, and ORB skipping the day cleanly instead of crashing."""

from datetime import date
from types import SimpleNamespace

import pytest
from eventkit import Event

from horizon_trader.execution import ibkr
from horizon_trader.intraday import orb_live, scanner_log


class ProbeIB:
    def __init__(self, code=None, stuck=False):
        self.errorEvent = Event("errorEvent")
        self.code, self.stuck, self.cancelled = code, stuck, False

    def qualifyContracts(self, *cs):
        if self.stuck:
            raise TimeoutError()
        return list(cs)

    def reqMktData(self, c, *a):
        if self.code:
            self.errorEvent.emit(7, self.code, "No market data during competing live session", c)

    def sleep(self, s):
        pass

    def cancelMktData(self, c):
        self.cancelled = True


def test_market_data_blocked_only_on_10197():
    blocked = ProbeIB(code=10197)
    assert ibkr.market_data_blocked(blocked, wait=1.0) and blocked.cancelled
    assert not ibkr.market_data_blocked(ProbeIB(code=2104), wait=0.05)  # farm OK notice
    assert not ibkr.market_data_blocked(ProbeIB(), wait=0.05)
    assert not ibkr.market_data_blocked(ProbeIB(stuck=True), wait=0.05)  # caller re-raises
    later = ProbeIB(code=10197)
    ibkr.market_data_blocked(later, wait=0.05)
    assert len(later.errorEvent) == 0  # handler removed


def test_alert_once_per_day_across_jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    sent = []

    def send(title, body, level):
        sent.append((title, body, level))

    d = date(2026, 11, 16)
    assert ibkr.alert_market_data_in_use("observer", send=send, today=d)
    assert not ibkr.alert_market_data_in_use("ORB scanner", send=send, today=d)
    assert len(sent) == 1 and sent[0][2] == "urgent" and "observer" in sent[0][1]
    assert (tmp_path / "logs" / "2026-11-16-ibkr-10197.alerted").exists()
    assert ibkr.alert_market_data_in_use("observer", send=send, today=date(2026, 11, 17))

    def no_channel(*a):
        raise SystemExit("no alert channel")

    assert ibkr.alert_market_data_in_use("x", send=no_channel, today=date(2026, 11, 18))


def _scan_times_out(monkeypatch, blocked: bool):
    def timeout(*a, **k):
        raise TimeoutError()

    alerts = []
    monkeypatch.setattr(orb_live, "_wait_until", lambda *a: None)
    monkeypatch.setattr(scanner_log, "run_scan", timeout)
    monkeypatch.setattr(ibkr, "market_data_blocked", lambda ib: blocked)
    monkeypatch.setattr(ibkr, "alert_market_data_in_use", lambda where: alerts.append(where))
    return alerts


def test_orb_skips_cleanly_when_a_live_login_holds_the_data(monkeypatch):
    alerts = _scan_times_out(monkeypatch, blocked=True)
    log = {}
    got = orb_live.scan_and_plan(SimpleNamespace(), date(2026, 11, 16), None, 5_000.0, log)
    assert got == (None, None)
    assert log["decision"].startswith("skipped:") and "10197" in log["decision"]
    assert alerts == ["ORB scanner (09:35)"]


def test_orb_scanner_timeout_without_10197_still_raises(monkeypatch):
    alerts = _scan_times_out(monkeypatch, blocked=False)
    with pytest.raises(TimeoutError):
        orb_live.scan_and_plan(SimpleNamespace(), date(2026, 11, 16), None, 5_000.0, {})
    assert alerts == []
