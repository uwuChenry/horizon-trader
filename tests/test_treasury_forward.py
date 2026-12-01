"""Treasury calendar forward-test ledger (diversifiers/treasury_forward.py)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from horizon_trader.dashboard import live_view
from horizon_trader.diversifiers import treasury_forward as TF
from horizon_trader.execution.costs import ibkr_costs
from horizon_trader.execution.ledger import Ledger

SCHED = pd.DataFrame({
    "window": ["M", "F", "M"],
    "buy_close": pd.to_datetime(["2026-11-25", "2026-12-07", "2026-12-08"]),
    "sell_close": pd.to_datetime(["2026-11-30", "2026-12-10", "2026-12-11"]),
})  # fmt: skip


def closes():
    idx = pd.bdate_range("2026-11-24", "2026-12-14")
    return pd.Series([100.0 + 0.1 * i for i in range(len(idx))], index=idx)


def test_windows_merge_and_hold_only_between_buy_and_sell_closes():
    on = TF.in_position(closes().index, SCHED)
    held = list(on[on].index.strftime("%m-%d"))
    # 11-25 .. 11-27 into 11-30; 12-07 .. 12-10 merged with 12-08 .. 12-11 (touching windows)
    assert held == ["11-25", "11-26", "11-27", "12-07", "12-08", "12-09", "12-10"]


def test_build_trades_at_the_closes_and_pays_the_commission():
    px = closes()
    eq, fills, cash, shares = TF.build(px, SCHED, ibkr_costs("tiered", 0.0))
    assert list(fills["time"].str[:10]) == ["2026-11-25", "2026-11-30", "2026-12-07", "2026-12-11"]
    assert list(fills["quantity"] > 0) == [True, False, True, False]
    assert shares == 0 and eq["date"].iloc[0] == "2026-11-24"
    assert eq["equity"].iloc[0] == TF.STARTING_CASH
    gross = TF.STARTING_CASH * px["2026-11-30"] / px["2026-11-25"]
    after_first = eq.set_index("date").loc["2026-11-30", "equity"]
    assert gross - 2.0 < after_first < gross  # two ~$0.5 commissions
    assert (fills["commission"] > 0).all()


def test_build_ignores_closes_before_the_start_and_is_flat_before_the_first_buy():
    px = pd.concat([pd.Series([1.0], index=[pd.Timestamp("2026-11-20")]), closes()])
    eq, fills, _, _ = TF.build(px, SCHED, ibkr_costs("tiered", 0.0))
    assert eq["date"].iloc[0] == "2026-11-24" and fills["time"].iloc[0].startswith("2026-11-25")


def test_write_makes_a_live_page_ledger(tmp_path):
    px = closes().loc[:"2026-11-27"]  # mid-window: still holding
    eq = TF.write(px, SCHED, root=tmp_path)
    folder = Ledger.directory(TF.LEDGER, tmp_path)
    assert (folder / "equity.csv").exists() and (folder / "fills.csv").exists()
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    assert set(state["holdings"]) == {"IEF"} and state["holdings"]["IEF"] > 0
    marks = json.loads((folder / "marks.json").read_text(encoding="utf-8"))
    assert marks["date"] == "2026-11-27" and marks["prices"]["IEF"] == pytest.approx(px.iloc[-1])
    TF.write(px, SCHED, root=tmp_path)  # rebuilt, not appended
    assert len(pd.read_csv(folder / "equity.csv")) == len(eq)
    assert "1 of 3" not in TF.summary(eq, SCHED) and "0 of 3" in TF.summary(eq, SCHED)
    m = live_view.meta(TF.LEDGER)
    assert m["broker"] == "Simulator" and m["benchmarks"] == ["IEF"] and m["kind"] == "shadow"


def test_frozen_schedule_matches_the_protocol():
    s = TF.load_schedule()
    assert (s["window"] == "M").sum() == 13 and (s["window"] == "F").sum() == 8
    assert s["buy_close"].min() == pd.Timestamp("2026-11-25")
    assert pd.Timestamp("2027-10-27") not in set(pd.to_datetime(s["fomc_date"].str[:10]))
