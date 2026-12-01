"""Re-score the daily-book studies with idle cash credited (research/scoring_audit/).

    uv run python -m horizon_trader.backtest.rescore_books

Re-runs, with the studies' own settings: the CLAUDE.md sleeve table ($5k Tiered,
settings.yaml), book_variants_15k (V0-V3, $15k, $0 commission) and book_upgrade_15k (S0-S4b and
the 2021+ intraday overlays). Each run gets three Sharpes: at a 0% rate, excess of T-bills on
the whole account with idle cash earning nothing (how book_variants/book_upgrade scored), and
cash-aware (backtest.excess). The pre-registered pass rules are re-applied to the cash-aware
numbers. The cash-aware V3-minus-RSI(2) book is saved for the diversifier re-score.
"""

from __future__ import annotations

import importlib.util

import pandas as pd

from horizon_trader.backtest import excess as X
from horizon_trader.backtest import run as R
from horizon_trader.config import REPO_ROOT, load_settings
from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs
from horizon_trader.portfolio import apply_risk_limits, combine_history
from horizon_trader.sleeves import build_sleeve

OUT = REPO_ROOT / "research" / "scoring_audit"
START = "2008-01-01"
HALVES = (("2008", "2016"), ("2017", "2026"))
OV_HALVES = (("2021-11-15", "2023-12-31"), ("2024-01-01", "2026-12-31"))
EXP = REPO_ROOT / "config" / "experiments"
VARIANTS = {
    "V0 current book": REPO_ROOT / "config" / "settings.yaml",
    "V1 risk parity for trend": EXP / "risk_parity.yaml",
    "V2 vol-managed QQQ": EXP / "volmanaged_qqq.yaml",
    "V3 both": EXP / "riskparity_volmanaged_qqq.yaml",
}
costs.IBKR_PLANS.setdefault("zero", S.ZERO)


def upgrade_module():
    path = REPO_ROOT / "research" / "book_upgrade_15k" / "run_steps.py"
    spec = importlib.util.spec_from_file_location("run_steps", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def three_ways(name: str, r: pd.Series, x: pd.Series | None, rf: pd.Series, halves) -> dict:
    """rf = 0, T-bill on all equity (cash idle at 0), and cash-aware, full period and halves."""
    r = r.dropna()
    cc = X.credited(r, x, rf) if x is not None else r
    row = {"run": name, "mean exposure": float(x.reindex(r.index).mean()) if x is not None else 1}
    row["Sharpe rf=0"] = X.sharpe_rf0(r)
    old, new = X.stats(r, rf), X.stats(cc, rf)
    row |= {"Sharpe T-bill on all": old["Sharpe"], "Sharpe cash-aware": new["Sharpe"]}
    row |= {"CAGR as run": old["CAGR"], "CAGR cash-aware": new["CAGR"], "max_DD": new["max_DD"]}
    for i, (a, b) in enumerate(halves, 1):
        row[f"h{i} T-bill on all"] = X.stats(r.loc[a:b], rf)["Sharpe"]
        row[f"h{i} cash-aware"] = X.stats(cc.loc[a:b], rf)["Sharpe"]
        row[f"CAGR h{i} as run"] = X.stats(r.loc[a:b], rf)["CAGR"]
        row[f"CAGR h{i} cash-aware"] = X.stats(cc.loc[a:b], rf)["CAGR"]
    return row


def run_result(res, closes: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    eq = res.equity
    return eq.pct_change().dropna(), X.long_exposure(res.trades, closes, eq)


def core_table(rf: pd.Series) -> pd.DataFrame:
    s = load_settings()
    closes = R.load_universe_bars(s)["close"]
    rows = []
    for label, res in R.backtest(s, START).items():
        r, x = run_result(res, closes)
        rows.append(three_ways(label, r, x, rf, HALVES))
    return pd.DataFrame(rows).set_index("run")


def variants(rf: pd.Series) -> pd.DataFrame:
    rows = []
    for name, path in VARIANTS.items():
        s = load_settings(path)
        s.account.starting_cash, s.costs.plan = 15_000, "zero"
        closes = R.load_universe_bars(s)["close"]
        res = R.backtest(s, START)
        rows.append(three_ways(name, *run_result(res["combined"], closes), rf, HALVES))
        if name.startswith("V0"):
            spy = res["SPY buy&hold"]
            rows.append(three_ways("SPY buy & hold", *run_result(spy, closes), rf, HALVES))
        if name.startswith("V1"):
            rp = res.get("position_riskparity")
            if rp is not None:
                rows.append(three_ways("risk parity sleeve alone", *run_result(rp, closes), rf,
                                       HALVES))  # fmt: skip
        if name.startswith("V0") and "position_trend" in res:
            rows.append(three_ways("trend sleeve alone", *run_result(res["position_trend"],
                                   closes), rf, HALVES))  # fmt: skip
    t = pd.DataFrame(rows).set_index("run")
    v0 = t.loc["V0 current book"]
    for name in VARIANTS:
        if name.startswith("V0"):
            continue
        for kind in ("T-bill on all", "cash-aware"):
            cols = (f"Sharpe {kind}", f"h1 {kind}", f"h2 {kind}")
            t.loc[name, f"PASS ({kind})"] = all(t.loc[name, c] > v0[c] for c in cols)
    return t


def upgrade(rf: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    U = upgrade_module()
    s = load_settings(U.V3)
    s.account.starting_cash, s.costs.plan = U.CAPITAL, "zero"
    bars = R.load_universe_bars(s)
    closes = bars["close"]
    hist = {n: build_sleeve(n, c).weights_history(closes) for n, c in s.sleeves.items()}
    alloc0 = {n: c.allocation for n, c in s.sleeves.items()}
    hist2 = {n: h for n, h in hist.items() if n != U.DROP}
    kept = sum(alloc0[n] for n in hist2)
    alloc2 = {n: alloc0[n] * U.BUDGET / kept for n in hist2}
    alloc3 = U.risk_allocations(hist2, closes, alloc2)
    targets = {
        "S0 V3 book": apply_risk_limits(combine_history(hist, alloc0), s.risk),
        "S2 drop RSI(2)": apply_risk_limits(combine_history(hist2, alloc2), s.risk),
        "S3 size by risk": apply_risk_limits(U.combine_dynamic(hist2, alloc3), s.risk),
    }
    r, x = {}, {}
    for name, tg in targets.items():
        r[name], x[name] = run_result(R.run_targets(tg, bars, START, s), closes)
    rows = [three_ways(n, r[n], x[n], rf, HALVES) for n in targets]
    for lev_name, base in (("S4 1.5x leverage", "S3 size by risk"),
                           ("S4b 1.5x on S2 (post hoc)", "S2 drop RSI(2)")):  # fmt: skip
        gross = targets[base].abs().sum(axis=1).shift(1)
        old = U.levered(r[base], gross, rf)  # as registered: margin charged, idle cash at 0
        new = X.credited(U.LEVERAGE * r[base], U.LEVERAGE * x[base], rf)
        row = three_ways(lev_name, old, None, rf, HALVES)
        cc = X.stats(new, rf)
        row |= {"mean exposure": float(U.LEVERAGE * x[base].mean()),
                "Sharpe cash-aware": cc["Sharpe"], "CAGR cash-aware": cc["CAGR"],
                "max_DD": cc["max_DD"]}  # fmt: skip
        for i, (a, b) in enumerate(HALVES, 1):
            h = X.stats(new.loc[a:b], rf)
            row[f"h{i} cash-aware"], row[f"CAGR h{i} cash-aware"] = h["Sharpe"], h["CAGR"]
        rows.append(row)
        r[lev_name] = new
    t = pd.DataFrame(rows).set_index("run")
    for kind in ("T-bill on all", "cash-aware"):
        sh = f"Sharpe {kind}"
        t.loc["S2 drop RSI(2)", f"PASS ({kind})"] = (
            t.loc["S2 drop RSI(2)", sh] >= t.loc["S0 V3 book", sh]
        )
        t.loc["S3 size by risk", f"PASS ({kind})"] = all(
            t.loc["S3 size by risk", c] > t.loc["S2 drop RSI(2)", c]
            for c in (sh, f"h1 {kind}", f"h2 {kind}")
        )
    for kind, cagr in (("T-bill on all", "as run"), ("cash-aware", "cash-aware")):
        t.loc["S4 1.5x leverage", f"PASS ({kind})"] = all(
            t.loc["S4 1.5x leverage", f"CAGR h{i} {cagr}"]
            > t.loc["S3 size by risk", f"CAGR h{i} {cagr}"]
            for i in (1, 2)
        ) and (t.loc["S4 1.5x leverage", "max_DD"] >= -0.20)

    # 2021+ overlays: ORB + QQQ noise on the same account (intraday, no overnight financing)
    st = S.load()
    ov = []
    s4_old = U.levered(r["S3 size by risk"], targets["S3 size by risk"].abs().sum(axis=1)
                       .shift(1), rf)  # fmt: skip
    for label, book_old, book_new in (("S4", s4_old, r["S4 1.5x leverage"]),):
        for extra in ("", "+ ORB + QQQ noise"):
            add = (st["orb"] + st["qqq_noise"]) if extra else 0.0
            o = (book_old + add).loc[U.OV_START :].dropna()
            n = (book_new + add).loc[U.OV_START :].dropna()
            row = {"run": f"{label} {extra}".strip()}
            so, sn = X.stats(o, rf), X.stats(n, rf)
            row |= {"Sharpe T-bill on all": so["Sharpe"], "Sharpe cash-aware": sn["Sharpe"],
                    "CAGR as run": so["CAGR"], "CAGR cash-aware": sn["CAGR"],
                    "max_DD": sn["max_DD"]}  # fmt: skip
            ov.append(row)
    book_cc = X.credited(r["S2 drop RSI(2)"], x["S2 drop RSI(2)"], rf)
    return t, pd.DataFrame(ov).set_index("run"), book_cc


def main() -> None:
    rf = load_bars(["^IRX"])["close"]["^IRX"].shift(1) / 100 / 252
    OUT.mkdir(parents=True, exist_ok=True)
    fmt = {"display.width": 300, "display.max_columns": 40}
    print("== CLAUDE.md sleeve table ($5k IBKR Tiered, settings.yaml) ==", flush=True)
    core = core_table(rf)
    print("== book_variants_15k ==", flush=True)
    var = variants(rf)
    print("== book_upgrade_15k ==", flush=True)
    up, ov, book_cc = upgrade(rf)
    with pd.option_context(*[a for kv in fmt.items() for a in kv]):
        for title, t in (("core", core), ("variants", var), ("upgrade", up), ("overlays", ov)):
            print(f"\n== {title} ==\n{t.round(3).to_string()}")
            t.to_csv(OUT / f"books_{title}.csv", float_format="%.4f", lineterminator="\n")
    book_cc.rename("book").to_frame().to_parquet(S.cache_dir() / "book_cash_aware.parquet")
    print(f"saved {OUT}/books_*.csv and the cash-aware book stream")


if __name__ == "__main__":
    main()
