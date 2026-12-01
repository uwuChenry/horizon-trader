"""Journal trade (Alpaca paper): contract choice, order working, ledgers, controls, guards."""

import math

import numpy as np
import pandas as pd
import pytest

from horizon_trader.agents import journal_trader as JT
from horizon_trader.execution.alpaca_broker import OrderInfo
from horizon_trader.execution.ledger import Ledger, is_option


def occ(expiry: str, right: str, strike: float) -> str:
    return f"QQQ{expiry[2:4]}{expiry[5:7]}{expiry[8:10]}{right}{int(strike * 1000):08d}"


def option_price(sym: str, spot: float) -> float:
    k, right = int(sym[-8:]) / 1000, sym[-9]
    intrinsic = max(spot - k, 0) if right == "C" else max(k - spot, 0)
    return intrinsic + 0.8 * math.exp(-(((k - spot) / 2) ** 2)) + 0.05


class FakeMarket:
    def __init__(self):
        self.days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-11-02", "2026-12-31")]

    def expiries(self, symbol):
        return self.days

    def chain(self, symbol, expiry):
        strikes = np.arange(80.0, 121.0, 1.0)

        def side(r):
            return pd.DataFrame({"contractSymbol": [occ(expiry, r, k) for k in strikes],
                                 "strike": strikes, "impliedVolatility": 0.2})  # fmt: skip

        return side("C"), side("P")

    def spot(self, symbol):
        return 100.0


class FakeBroker:
    """Fills an order only when it's marketable (limit at or through the far side)."""

    def __init__(self, close="16:00"):
        self.close, self.pos, self.orders, self.sent = close, {}, {}, []
        self.spot = {"QQQ": 100.0, "TQQQ": 50.0}
        self.flags = {"shortable": True, "easy_to_borrow": True}
        self.last_quote_source = "fake"
        self.fill = True

    def session(self, day):
        return ("09:30", self.close)

    def positions(self):
        return {s: q for s, q in self.pos.items() if q}

    def stock_quote(self, s):
        return (self.spot[s] - 0.01, self.spot[s] + 0.01)

    def option_quotes(self, syms):
        return {s: (option_price(s, self.spot["QQQ"]) - 0.02,
                    option_price(s, self.spot["QQQ"]) + 0.02) for s in syms}  # fmt: skip

    def asset(self, s):
        return self.flags

    def submit(self, spec):
        leg = spec.legs[0]
        bid, ask = (self.option_quotes([leg.symbol])[leg.symbol] if is_option(leg.symbol)
                    else self.stock_quote(leg.symbol))  # fmt: skip
        buy = leg.side == "buy"
        px = spec.limit if spec.limit is not None else (ask if buy else bid)
        ok = self.fill and (spec.limit is None or (buy and px >= ask - 1e-9)
                            or (not buy and px <= bid + 1e-9))  # fmt: skip
        info = OrderInfo(spec.client_id, "filled" if ok else "new", spec.qty if ok else 0.0,
                         px if ok else None, "2026-11-05 15:45:00")  # fmt: skip
        if ok:
            self.pos[leg.symbol] = self.pos.get(leg.symbol, 0) + (spec.qty if buy else -spec.qty)
        self.orders[spec.client_id] = info
        self.sent.append(spec)
        return info

    def order(self, cid):
        return self.orders.get(cid)

    def cancel(self, cid):
        o = self.orders.get(cid)
        if o is not None and not o.final:
            o.status = "canceled"

    def position_marks(self):
        out = {}
        for s in self.pos:
            q = self.option_quotes([s])[s] if is_option(s) else self.stock_quote(s)
            out[s] = sum(q) / 2
        return out


def vote(direction):
    return lambda today: {"vote": {"QQQ_1": {"direction": direction,
                                             "by_model": {"astra": {"direction": direction,
                                                                    "p_up": 60}}}}}  # fmt: skip


def ledgers():
    return {k: Ledger.load(n, JT.START_CASH[k]) for k, n in JT.LEDGERS.items()}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("HT_DATA_DIR", str(tmp_path))
    return tmp_path


class Accounts:
    """The two paper accounts (TQQQ, options) sharing one price feed."""

    def __init__(self):
        self.tqqq, self.option = FakeBroker(), FakeBroker()
        self.option.spot = self.tqqq.spot

    def __getitem__(self, key):
        return {"tqqq": self.tqqq, "option": self.option}[key]

    def set(self, **kw):
        for b in (self.tqqq, self.option):
            for k, v in kw.items():
                setattr(b, k, v)


def run(acc, day, direction, **kw):
    brokers = {"tqqq": acc.tqqq, "option": acc.option}
    return JT.run(brokers, FakeMarket(), today=day, loader=vote(direction),
                  sleep=lambda s: None, **kw)  # fmt: skip


def test_pick_contracts_one_sd_in_the_money_from_the_straddle():
    pick = JT.pick_contracts(FakeMarket(), FakeBroker(), "2026-11-05")
    assert pick["expiry"] == "2026-11-06"
    sd = pick["straddle"] / (JT.STRADDLE_TO_SD * 100.0)
    assert pick["call_strike"] == round(100 * (1 - sd))
    assert pick["put_strike"] == round(100 * (1 + sd))
    assert pick["call"] == occ("2026-11-06", "C", pick["call_strike"])


def test_up_then_down_then_none(env):
    a = Accounts()
    out = run(a, "2026-11-05", "up")
    call = occ("2026-11-06", "C", 98)
    assert a.option.positions() == {call: 1} and a.tqqq.positions() == {"TQQQ": 99}
    led = ledgers()
    assert led["option"].holdings == {call: 1} and led["tqqq"].holdings == {"TQQQ": 99}
    ask = JT.cents(option_price(call, 100) + 0.02, "buy")
    assert led["option"].cash == pytest.approx(JT.START_CASH["option"] - 100 * ask)
    assert len(out["opened"]) == 2 and not out["problems"]
    # the buy worked up from the mid in STEPS before it filled at the ask
    buys = [s for s in a.option.sent if s.legs[0].symbol == call]
    assert len(buys) == JT.STEPS + 1 and buys[-1].limit == pytest.approx(ask)
    assert not [s for s in a.tqqq.sent if is_option(s.legs[0].symbol)]

    a.tqqq.spot["QQQ"], a.tqqq.spot["TQQQ"] = 101.0, 51.5
    out = run(a, "2026-11-06", "down")
    put = occ("2026-11-09", "P", 103)
    assert a.option.positions() == {put: 1}
    equity = Ledger.load(JT.LEDGERS["tqqq"], 0).equity({"TQQQ": 51.5})
    assert a.tqqq.positions() == {"TQQQ": -math.floor(equity / 51.49)}
    state = JT.load_state()
    ctl = state["days"]["2026-11-05"]["controls"]
    assert ctl["exit"][call] == pytest.approx(option_price(call, 101))
    t = JT.controls(state)
    assert len(t) == 1 and t.iloc[0]["vote $"] == pytest.approx(t.iloc[0]["call $"])

    out = run(a, "2026-11-09", "none")
    assert a.option.positions() == {} and a.tqqq.positions() == {}
    assert ledgers()["tqqq"].holdings == {}
    assert "controls" in JT.load_state()["days"]["2026-11-09"] and not out["problems"]
    eq = pd.read_csv(env / "live" / JT.LEDGERS["tqqq"] / "equity.csv")
    assert list(eq["date"]) == ["2026-11-05", "2026-11-06", "2026-11-09"]


def test_kill_switch_and_early_close_mean_exits_only(env):
    a = Accounts()
    run(a, "2026-11-05", "up")
    (env / "live" / "KILL").write_text("")
    out = run(a, "2026-11-06", "up")
    assert a.option.positions() == {} and a.tqqq.positions() == {} and not out["opened"]
    (env / "live" / "KILL").unlink()
    run(a, "2026-11-09", "up")
    a.set(close="13:00")
    out = run(a, "2026-11-10", "up")
    assert a.option.positions() == {} and a.tqqq.positions() == {} and not out["opened"]
    assert JT.load_state()["days"]["2026-11-10"]["signal"] == "none"


def test_each_account_must_reconcile_with_its_own_ledger(env):
    a = Accounts()
    a.tqqq.pos["SPY"] = 5
    with pytest.raises(JT.GuardError, match="ALPACA_JOURNAL_TQQQ account.*SPY: ours \\+0"):
        run(a, "2026-11-05", "up")
    a = Accounts()
    run(a, "2026-11-05", "up")
    a.tqqq.pos.update(a.option.pos)  # an option showing up in the TQQQ account is a gap too
    with pytest.raises(JT.GuardError, match="ALPACA_JOURNAL_TQQQ account"):
        run(a, "2026-11-06", "up")


def test_no_vote_means_flat_and_unfilled_buys_are_reported(env):
    a = Accounts()
    JT.run({"tqqq": a.tqqq, "option": a.option}, FakeMarket(), today="2026-11-05",
           loader=lambda d: None, sleep=lambda s: None)  # fmt: skip
    assert a.option.positions() == {} and a.tqqq.positions() == {}
    assert JT.load_state()["days"]["2026-11-05"]["why"] == "no v2 vote yet"
    a.set(fill=False)
    out = run(a, "2026-11-06", "up")
    assert any("no fill buying" in p for p in out["problems"])
    assert any("TQQQ order" in p for p in out["problems"])
    assert ledgers()["option"].holdings == {} and a.option.positions() == {}


def test_short_needs_an_easy_to_borrow_tqqq(env):
    a = Accounts()
    a.tqqq.flags = {"shortable": True, "easy_to_borrow": False}
    out = run(a, "2026-11-05", "down")
    assert a.tqqq.positions() == {} and any("not shortable" in p for p in out["problems"])
    assert any(is_option(s) and s[-9] == "P" for s in a.option.positions())
