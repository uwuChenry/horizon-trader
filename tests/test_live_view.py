"""Live pages: cost basis, marks, intraday trades and the two-broker comparison."""

import json

import numpy as np
import pandas as pd
import pytest

from horizon_trader.dashboard import live_view as V


def fills(rows):
    f = pd.DataFrame(rows, columns=["time", "symbol", "quantity", "price", "commission"])
    f["time"] = pd.to_datetime(f["time"])
    return f


def test_cost_basis_average_cost_reduce_flip_and_close():
    f = fills([
        ("2026-11-02 09:30", "A", 10, 100.0, 1.0),
        ("2026-11-03 09:30", "A", 10, 110.0, 1.0),   # avg 105
        ("2026-11-04 09:30", "A", -5, 120.0, 1.0),   # realize 5 x 15 = 75, avg stays 105
        ("2026-11-05 09:30", "B", -4, 50.0, 0.0),    # short
        ("2026-11-06 09:30", "B", 6, 40.0, 0.0),     # cover 4 (+40), flip to +2 at 40
        ("2026-11-07 09:30", "C", 1, 10.0, 0.0),
        ("2026-11-08 09:30", "C", -1, 12.0, 0.0),    # closed: no average
    ])  # fmt: skip
    b = V.cost_basis(f)
    assert b.loc["A", "qty"] == 15 and b.loc["A", "avg_cost"] == pytest.approx(105)
    assert b.loc["A", "realized"] == pytest.approx(75) and b.loc["A", "commissions"] == 3
    assert b.loc["B", "qty"] == 2 and b.loc["B", "avg_cost"] == 40
    assert b.loc["B", "realized"] == pytest.approx(40)
    assert b.loc["B", "opened"] == pd.Timestamp("2026-11-06 09:30")
    assert b.loc["C", "qty"] == 0 and pd.isna(b.loc["C", "avg_cost"])
    assert b.loc["C", "realized"] == pytest.approx(2)
    # realized % = P&L / average cost of what was closed; a short's cost is its sale price
    assert b.loc["A", "realized_pct"] == pytest.approx(75 / (5 * 105))
    assert b.loc["B", "realized_pct"] == pytest.approx(40 / (4 * 50))
    assert b.loc["C", "realized_pct"] == pytest.approx(0.2)


def test_realized_pct_weights_every_round_trip_by_dollars():
    b = V.cost_basis(fills([
        ("2026-11-02", "D", 10, 10.0, 0), ("2026-11-03", "D", -10, 11.0, 0),  # +10 on 100
        ("2026-11-04", "D", 1, 100.0, 0), ("2026-11-05", "D", -1, 80.0, 0),   # -20 on 100
    ]))  # fmt: skip
    assert b.loc["D", "closed_cost"] == pytest.approx(200)
    assert b.loc["D", "realized_pct"] == pytest.approx(-10 / 200)
    assert pd.isna(V.cost_basis(fills([("2026-11-02", "E", 1, 5.0, 0)])).loc["E", "realized_pct"])


def test_closed_positions_one_row_per_flat_to_flat_like_the_open_table():
    f = fills([
        ("2026-11-02 09:30", "A", 10, 100.0, 1.0),
        ("2026-11-03 09:30", "A", 10, 110.0, 1.0),   # avg entry 105
        ("2026-11-04 09:30", "A", -5, 120.0, 1.0),
        ("2026-11-06 09:30", "A", -15, 100.0, 1.0),  # flat: exit (600 + 1500) / 20 = 105
        ("2026-11-09 09:30", "A", 4, 50.0, 0.0),     # second position
        ("2026-11-10 09:30", "A", -4, 55.0, 0.0),
        ("2026-11-05 09:30", "B", -4, 50.0, 2.0),    # short
        ("2026-11-06 09:30", "B", 6, 40.0, 3.0),     # cover 4 and flip to +2 (still open)
        ("2026-11-02 09:30", "C", 3, 10.0, 0.0),     # never closed
    ])  # fmt: skip
    c = V.closed_positions(f.sort_values("time", kind="stable"))
    assert list(c.columns) == V.CLOSED_COLUMNS and len(c) == 3
    first, second = c[c["symbol"] == "A"].iloc[1], c[c["symbol"] == "A"].iloc[0]  # newest first
    assert first["qty"] == 20 and first["avg_cost"] == 105 and first["exit"] == pytest.approx(105)
    assert first["cost"] == 2100 and first["value"] == pytest.approx(2100)
    assert first["realized"] == pytest.approx(0) and first["commissions"] == 4
    assert first["net_pct"] == pytest.approx(-4 / 2100) and first["days"] == 4
    assert first["fills"] == 4
    # realized matches the average-cost bookkeeping (75 on the trim, -75 on the rest)
    assert c[c["symbol"] == "A"]["realized"].sum() == pytest.approx(
        V.cost_basis(f).loc["A", "realized"]
    )
    assert second["qty"] == 4 and second["realized_pct"] == pytest.approx(0.1)
    short = c[c["symbol"] == "B"].iloc[0]
    assert short["qty"] == -4 and short["cost"] == -200 and short["value"] == -160
    assert short["realized"] == pytest.approx(40) and short["realized_pct"] == pytest.approx(0.2)
    assert short["commissions"] == pytest.approx(2 + 3 * 4 / 6)  # the flip fill's fee is split
    sym = "SPY261218C00770000"
    opt = V.closed_positions(
        fills([("2026-11-02", sym, 2, 3.0, 0), ("2026-11-03", sym, -2, 4.5, 0)])
    )
    assert opt.iloc[0]["unit"] == "contracts" and opt.iloc[0]["realized"] == pytest.approx(300)
    assert V.closed_positions(fills([])).empty


def test_option_realized_pnl_uses_the_multiplier():
    sym = "SPY261218C00770000"
    assert V.is_option(sym) and not V.is_option("SPY") and V.multiplier(sym) == 100
    b = V.cost_basis(fills([("2026-11-02", sym, 2, 3.0, 0), ("2026-11-03", sym, -2, 4.5, 0)]))
    assert b.loc[sym, "realized"] == pytest.approx(300)


def test_splits_restate_earlier_fills_in_post_split_shares(tmp_path):
    (tmp_path / "splits.json").write_text(
        json.dumps({"through": "2026-11-20", "applied": ["SNDK 2026-11-20 x8", "junk"]})
    )
    splits = V.splits_applied(tmp_path)
    assert splits == [("SNDK", pd.Timestamp("2026-11-20"), 8.0)]
    f = fills(
        [("2026-11-09 09:30", "SNDK", 0.5, 800.0, 0), ("2026-11-21 09:30", "SNDK", 1, 110, 0)]
    )
    b = V.cost_basis(V.adjust_for_splits(f, splits))
    assert b.loc["SNDK", "qty"] == pytest.approx(5) and b.loc["SNDK", "avg_cost"] == 102


def test_positions_value_unrealized_weight_and_reconcile():
    basis = V.cost_basis(fills([("2026-11-02", "A", 10, 100.0, 0), ("2026-11-02", "B", -5, 20, 0)]))
    marks = {"A": {"price": 110.0, "date": "2026-11-03", "source": "ledger"},
             "B": {"price": 18.0, "date": "2026-11-03", "source": "ledger"}}  # fmt: skip
    rows = {r["symbol"]: r for r in V.positions({"A": 10, "B": -5, "Z": 1}, basis, marks, 2000)}
    a, b, z = rows["A"], rows["B"], rows["Z"]
    assert (
        a["value"] == 1100 and a["unrealized"] == 100 and a["unrealized_pct"] == pytest.approx(0.1)
    )
    assert a["weight"] == pytest.approx(0.55) and a["reconciled"]
    assert b["unrealized"] == pytest.approx(10) and b["unrealized_pct"] == pytest.approx(0.1)
    assert z["last"] is None and z["avg_cost"] is None and not z["reconciled"]


def test_marks_prefer_the_ledger_then_bar_cache_then_massive(tmp_path):
    folder, data = tmp_path / "live" / "x", tmp_path
    folder.mkdir(parents=True)
    (folder / "marks.json").write_text(json.dumps({"date": "2026-11-11", "prices": {"A": 1.5}}))
    (data / "bars").mkdir()
    idx = pd.to_datetime(["2026-11-10", "2026-11-11"])
    pd.DataFrame({"close": [9.0, 10.0]}, index=idx).to_parquet(data / "bars" / "B.parquet")
    day = data / "massive" / "day" / "2026"
    day.mkdir(parents=True)
    pd.DataFrame({"ticker": ["A", "C"], "close": [99.0, 7.0]}).to_parquet(
        day / "2026-11-11.parquet"
    )
    m = V.resolve_marks(folder, ["A", "B", "C", "D", "SPY261218C00770000"], data)
    assert m["A"] == {"price": 1.5, "date": "2026-11-11", "source": "ledger"}
    assert m["B"]["price"] == 10.0 and m["B"]["source"] == "bar cache"
    assert m["C"] == {"price": 7.0, "date": "2026-11-11", "source": "Massive close"}
    assert "D" not in m and "SPY261218C00770000" not in m


ORB_PLANS = {
    "2026-11-10": {"plan": {"ticker": "FA", "side": 1, "level": 21.41, "stop_px": 20.37},
                   "candidates": [{"ticker": "FA", "or_high": 21.4, "or_low": 20.9}],
                   "decision": "placed"},
    "2026-11-11": {"plan": {"ticker": "MIR", "side": -1, "level": 17.75, "stop_px": 18.82}},
}  # fmt: skip


def orb_fills(entry_fa=21.43):
    f = fills([
        ("2026-11-10 09:35:20", "FA", 48, entry_fa, 1.0),
        ("2026-11-11 09:30:19", "FA", -48, 21.39, 1.0),   # leftover sold at the next open
        ("2026-11-11 09:36:42", "MIR", -46, 17.70, 1.0),  # sold 5c below the trigger
        ("2026-11-11 15:59:32", "MIR", 46, 17.20, 1.0),
    ])  # fmt: skip
    f["ref_price"] = np.nan
    return f


def test_intraday_trades_join_the_orb_plan():
    t = V.trades(orb_fills(), ORB_PLANS).set_index("symbol")
    fa, mir = t.loc["FA"], t.loc["MIR"]
    assert fa["overnight"] and not mir["overnight"]
    assert fa["entry_slip_c"] == pytest.approx(2.0)  # bought 2c above the trigger
    assert mir["entry_slip_c"] == pytest.approx(5.0)  # sold 5c below it: also worse
    assert np.isnan(fa["exit_slip_c"])  # market exit: no reference price
    assert mir["R"] == pytest.approx(0.50 / 1.07) and mir["pnl"] == pytest.approx(46 * 0.5 - 2)
    assert fa["bps"] == pytest.approx((21.39 / 21.43 - 1) * 1e4)
    assert list(t.index) == ["MIR", "FA"]  # newest first


def test_trades_use_ref_price_when_the_runner_recorded_one():
    f = fills(
        [("2026-11-11 11:30", "QQQ", 5, 692.448, 0), ("2026-11-11 14:30", "QQQ", -5, 692.40, 0)]
    )
    f["ref_price"] = [692.46, 692.41]
    (t,) = V.trades(f).itertuples()
    assert t.entry_slip_c == pytest.approx(-1.2) and t.exit_slip_c == pytest.approx(1.0)
    assert np.isnan(t.R)


def test_pair_trades_side_by_side():
    mine = V.trades(orb_fills(21.41), ORB_PLANS)
    other = V.trades(orb_fills(21.39), ORB_PLANS).iloc[[1]]  # FA only
    p = V.pair_trades(mine, other).set_index("symbol")
    assert p.loc["FA", "entry_diff_c"] == pytest.approx(-2.0)  # other broker filled 2c better
    assert p.loc["FA", "pnl_diff"] == pytest.approx(48 * 0.02)
    assert np.isnan(p.loc["MIR", "other_pnl"])


def test_day_plan_symbols_and_days(tmp_path):
    plan = V.day_plan(ORB_PLANS, "2026-11-10")
    assert plan["or_high"] == 21.4 and plan["level"] == 21.41 and plan["decision"] == "placed"
    assert V.day_plan(ORB_PLANS, "2026-11-09") is None
    f = orb_fills()
    assert V.day_symbols(f, V.day_plan(ORB_PLANS, "2026-11-11"), pd.DataFrame(), "2026-11-11") == [
        "MIR", "FA"]  # fmt: skip
    (tmp_path / "days").mkdir()
    (tmp_path / "days" / "2026-11-12.json").write_text("{}")
    (tmp_path / "checks.jsonl").write_text(
        json.dumps({"time": "2026-11-13T10:00:03-05:00", "kind": "check", "price": 1}) + "\nbad\n"
    )
    assert V.trading_days(tmp_path, f) == ["2026-11-13", "2026-11-12", "2026-11-11", "2026-11-10"]


def test_meta_falls_back_for_unknown_ledgers():
    assert V.meta("orb")["style"] == "intraday" and V.meta("orb")["pair"] == "orb_alpaca_paper"
    new = V.meta("pead_alpaca_paper")
    assert new["broker"] == "Alpaca paper" and new["kind"] == "paper" and new["style"] == "position"
    assert V.meta("x_shadow")["broker"] == "Simulator"


def test_pair_trades_with_an_empty_side():
    mine = V.trades(orb_fills(), ORB_PLANS)
    empty = V.trades(fills([]))
    assert len(V.pair_trades(mine, empty)) == 2 and len(V.pair_trades(empty, mine)) == 2


def test_pair_fills_compares_the_same_order_two_ways():
    shadow = fills(
        [("2026-11-03 09:30", "SPY", 2, 100.0, 0.35), ("2026-11-03 09:30", "QQQ", 1, 50, 0)]
    )
    alpaca = fills([
        ("2026-11-03 09:30:02", "SPY", 1, 100.10, 0), ("2026-11-03 09:30:05", "SPY", 1, 100.30, 0),
        ("2026-11-04 09:30:01", "GLD", 1, 30.0, 0),
    ])  # fmt: skip
    (row,) = V.pair_fills(shadow, alpaca).itertuples()
    assert row.symbol == "SPY" and row.other_qty == 2 and row.other_price == pytest.approx(100.2)
    assert row.diff_bps == pytest.approx(20)  # Alpaca paid 20 bp more than the model
    assert V.pair_fills(shadow, fills([])).empty


def test_open_orders_are_judged_against_the_open_not_the_sizing_close():
    f = fills([("2026-11-09 09:30:02", "SNDK", 0.5988, 854.95, 0)])
    f["ref_price"], f["open_price"] = 835.06, 856.44  # sized on Friday's close, gapped up
    out = V.fill_slippage(f, {})
    assert out["ref"].iloc[0] == 856.44 and out["slip_c"].iloc[0] == pytest.approx(-149)
