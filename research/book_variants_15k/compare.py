"""Combined daily book variants at $15k and $0 commission (pre-registered: protocol.md).

    uv run python research/book_variants_15k/compare.py [--save]

Runs the normal backtester (backtest.run.backtest) for the current book and three variants,
at $15k with a $0-commission plan (SEC/FINRA fees on sells kept, 5 bps slippage), plus a
reference run at $5k IBKR Tiered. The $0 plan is added here, not in execution/costs.py,
so no live code changes.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd

from horizon_trader.backtest.metrics import summarize
from horizon_trader.backtest.run import backtest
from horizon_trader.config import REPO_ROOT, load_settings
from horizon_trader.datasources.store import load_bars
from horizon_trader.execution import costs

costs.IBKR_PLANS.setdefault(
    "zero",
    costs.CostModel(
        per_share=0.0, min_per_order=0.0, sec_fee_rate=costs.SEC_FEE, taf_per_share=costs.FINRA_TAF
    ),
)

HERE = Path(__file__).resolve().parent
VARIANTS = {
    "V0 current book": REPO_ROOT / "config" / "settings.yaml",
    "V1 risk parity for trend": REPO_ROOT / "config" / "experiments" / "risk_parity.yaml",
    "V2 vol-managed QQQ": REPO_ROOT / "config" / "experiments" / "volmanaged_qqq.yaml",
    "V3 both": REPO_ROOT / "config" / "experiments" / "riskparity_volmanaged_qqq.yaml",
}
SETUPS = {"$15k, $0 commission": (15_000, "zero"), "$5k, IBKR Tiered": (5_000, "tiered")}
HALVES = (("2008", "2016"), ("2017", "2026"))
START = "2008-01-01"


def excess_sharpe(equity: pd.Series, rf_daily: pd.Series) -> float:
    r = equity.pct_change().dropna()
    ex = r - rf_daily.reindex(r.index).ffill().fillna(0.0)
    return ex.mean() / ex.std() * math.sqrt(252)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--save", action="store_true", help="write results.csv and correlations.csv")
    args = p.parse_args()
    rf = load_bars(["^IRX"])["close"]["^IRX"].shift(1) / 100 / 252

    rows, corrs = [], {}
    for setup, (cash, plan) in SETUPS.items():
        for name, path in VARIANTS.items():
            s = load_settings(path)
            s.account.starting_cash = cash
            s.costs.plan = plan
            res = backtest(s, START)
            eq = res["combined"].equity
            st = summarize(eq, res["combined"].trades)
            row = {
                "setup": setup,
                "variant": name,
                "CAGR": st["CAGR"],
                "Sharpe_excess": excess_sharpe(eq, rf),
                "Sharpe_rf0": st["Sharpe"],
                "max_DD": st["max DD"],
                "costs_paid": st["commissions"],
                "final": st["final"],
            }
            for i, (a, b) in enumerate(HALVES, 1):
                row[f"Sharpe_excess_h{i}"] = excess_sharpe(eq.loc[a:b], rf)
            if setup.startswith("$15k") and name.startswith("V0"):
                spy = res["SPY buy&hold"].equity
                sp = summarize(spy)
                rows.append(
                    {
                        "setup": setup,
                        "variant": "SPY buy & hold",
                        "CAGR": sp["CAGR"],
                        "Sharpe_excess": excess_sharpe(spy, rf),
                        "Sharpe_rf0": sp["Sharpe"],
                        "max_DD": sp["max DD"],
                        "Sharpe_excess_h1": excess_sharpe(spy.loc["2008":"2016"], rf),
                        "Sharpe_excess_h2": excess_sharpe(spy.loc["2017":"2026"], rf),
                    }
                )
            rows.append(row)
            if setup.startswith("$15k") and name[:2] in ("V0", "V3"):
                sleeves = {k: v.equity.pct_change() for k, v in res.items()
                           if k not in ("combined", "SPY buy&hold")}  # fmt: skip
                corrs[name] = pd.DataFrame(sleeves).dropna().corr()

    table = pd.DataFrame(rows)
    main_rows = table[table["setup"].str.startswith("$15k")].set_index("variant")
    v0 = main_rows.loc["V0 current book"]
    for name in VARIANTS:
        if name.startswith("V0"):
            continue
        r = main_rows.loc[name]
        ok = all(r[k] > v0[k] for k in ("Sharpe_excess", "Sharpe_excess_h1", "Sharpe_excess_h2"))
        table.loc[(table["variant"] == name) & table["setup"].str.startswith("$15k"), "PASS"] = ok

    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(table.set_index(["setup", "variant"]).to_string(float_format=lambda v: f"{v:,.3f}"))
        for k, c in corrs.items():
            print(f"\nSleeve correlations, {k} ($15k, $0 commission):")
            print(c.round(2).to_string())
    if args.save:
        table.to_csv(HERE / "results.csv", index=False, float_format="%.4f")
        pd.concat(corrs, names=["variant"]).to_csv(HERE / "correlations.csv", float_format="%.3f")
        print("\nsaved to", HERE)


if __name__ == "__main__":
    main()
