"""Upgrade the daily book in four steps at $15k and $0 commission (pre-registered: protocol.md).

    uv run python research/book_upgrade_15k/run_steps.py [--save]

Daily steps (2008+): S0 = V3 book, S2 = drop RSI(2), S3 = inverse-vol sleeve sizing,
S4 = 1.5x leverage with IBKR margin interest. Overlays (2021-11+): ORB baseline (1.0x cap) and
QQQ noise (2% vol target, 1.5x cap) on the same account. $0 plans are added here, not in the
shared cost modules, so no live code changes.
"""

from __future__ import annotations

import argparse
import math
from functools import reduce
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.backtest import run as R
from horizon_trader.config import REPO_ROOT, load_settings
from horizon_trader.datasources.store import load_bars
from horizon_trader.execution import costs
from horizon_trader.intraday import market_momentum as MM
from horizon_trader.intraday import orb
from horizon_trader.intraday import orb_ideas as I
from horizon_trader.macro.fear_momentum import month_end_signal
from horizon_trader.portfolio import apply_risk_limits, combine_history
from horizon_trader.sleeves import build_sleeve

ZERO = costs.CostModel(
    per_share=0.0, min_per_order=0.0, sec_fee_rate=costs.SEC_FEE, taf_per_share=costs.FINRA_TAF
)
costs.IBKR_PLANS.setdefault("zero", ZERO)
orb.PLANS.setdefault("zero", ZERO)

HERE = Path(__file__).resolve().parent
V3 = REPO_ROOT / "config" / "experiments" / "riskparity_volmanaged_qqq.yaml"
CAPITAL = 15_000.0
START = "2008-01-01"
HALVES = (("2008", "2016"), ("2017", "2026"))
OV_START = "2021-11-15"
OV_HALVES = (("2021-11-15", "2023-12-31"), ("2024-01-01", "2026-12-31"))
BUDGET = 0.90  # capital share of the sleeves (10% stays reserved, as in settings.yaml)
VOL_WINDOW = 252
LEVERAGE = 1.5
MARGIN_SPREAD = 0.015  # IBKR Pro, USD balances under $100k: benchmark + 1.5%
DROP = "swing_meanrev"


# ------------------------------------------------------------------ daily book


def sleeve_returns(h: pd.DataFrame, closes: pd.DataFrame) -> pd.Series:
    """A sleeve's own daily return: yesterday's target weights x today's asset returns."""
    rets = closes.pct_change().reindex(columns=h.columns)
    return h.shift(1).mul(rets).sum(axis=1, min_count=1).fillna(0.0)


def risk_allocations(
    histories: dict[str, pd.DataFrame], closes: pd.DataFrame, fallback: dict[str, float]
) -> pd.DataFrame:
    """Month-end allocations proportional to 1 / trailing vol, scaled to BUDGET (causal)."""
    vol = pd.DataFrame(
        {n: sleeve_returns(h, closes).rolling(VOL_WINDOW).std() for n, h in histories.items()}
    )
    inv = 1.0 / vol.replace(0.0, np.nan)
    alloc = inv.div(inv.sum(axis=1), axis=0) * BUDGET
    alloc = alloc.apply(month_end_signal)
    missing = alloc.isna().any(axis=1)
    for n, a in fallback.items():
        alloc.loc[missing, n] = a
    return alloc


def combine_dynamic(histories: dict[str, pd.DataFrame], alloc: pd.DataFrame) -> pd.DataFrame:
    scaled = [h.mul(alloc[n].reindex(h.index).ffill(), axis=0) for n, h in histories.items()]
    return reduce(lambda a, b: a.add(b, fill_value=0.0), scaled).fillna(0.0)


def levered(r: pd.Series, gross: pd.Series, rf: pd.Series, lev: float = LEVERAGE) -> pd.Series:
    """lev x the book's return minus margin interest on the borrowed part of equity."""
    borrowed = (lev * gross.reindex(r.index).ffill().fillna(0.0) - 1.0).clip(lower=0.0)
    rate = rf.reindex(r.index).ffill().fillna(0.0) * 252 + MARGIN_SPREAD
    return lev * r - borrowed * rate / 252


# ------------------------------------------------------------------ stats


def stats(r: pd.Series, rf: pd.Series) -> dict:
    r = r.dropna()
    ex = r - rf.reindex(r.index).ffill().fillna(0.0)
    eq = (1 + r).cumprod()
    years = len(r) / 252
    return {
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Sharpe": ex.mean() / ex.std() * math.sqrt(252),
        "vol": r.std() * math.sqrt(252),
        "max_DD": (eq / eq.cummax() - 1).min(),
    }


def beats(table: pd.DataFrame, a: str, b: str, cols, allow_tie: int = 0) -> bool:
    """Row a beats row b on every column (>= instead of > when allow_tie)."""
    if allow_tie:
        return all(table.loc[a, k] >= table.loc[b, k] for k in cols)
    return all(table.loc[a, k] > table.loc[b, k] for k in cols)


def row(name: str, r: pd.Series, rf: pd.Series, halves) -> dict:
    out = {"step": name, **stats(r, rf)}
    for i, (a, b) in enumerate(halves, 1):
        h = stats(r.loc[a:b], rf)
        out[f"Sharpe_h{i}"], out[f"CAGR_h{i}"] = h["Sharpe"], h["CAGR"]
    return out


# ------------------------------------------------------------------ intraday sleeves


def intraday_returns() -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    """Daily returns and intraday gross exposure of ORB and QQQ noise on $15k, $0 plans."""
    trades = orb.build_trades(I.RULES)
    cal = pd.DatetimeIndex(sorted(trades["date"].unique()))
    cal = cal[cal >= OV_START]
    picks = I.select(trades, I.IDEAS[0], pd.Series(dtype=int))
    trig = picks[picks["triggered"].astype(bool)]
    keys = sorted({(r.date, r.ticker) for r in trig.itertuples()})
    sim = I.simulate(picks, I.IDEAS[0], I.Bars.load(trades, keys))
    acct = orb.Account(equity=CAPITAL, top_n=1, plan="zero", slippage=None, leverage=1.0)
    orb_eq, fills = orb.run_portfolio(sim[sim["date"].isin(cal)], acct, cal)
    orb_x = (fills["qty"] * fills["entry_fill"]) / fills["date"].map(orb_eq.shift(1).to_dict())
    orb_x = orb_x.groupby(fills["date"]).sum()

    qbars, qcal, strategies = MM.build("QQQ")
    qcal = qcal[qcal >= OV_START]
    t = strategies["noise"]
    qacct = MM.Account(equity=CAPITAL, plan="zero", slippage=0.005, vol_target=0.02, leverage=1.5)
    q_eq, qfills = MM.run_portfolio(t[t["date"].isin(qcal)], qbars.daily, qacct, qcal)
    q_lev = qfills.groupby("date")["lev"].first()
    return orb_eq.pct_change(), q_eq.pct_change(), orb_x, q_lev


# ------------------------------------------------------------------ main


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--save", action="store_true", help="write CSVs next to this script")
    args = p.parse_args()

    settings = load_settings(V3)
    settings.account.starting_cash = CAPITAL
    settings.costs.plan = "zero"
    bars = R.load_universe_bars(settings)
    closes = bars["close"]
    rf = load_bars(["^IRX"])["close"]["^IRX"].shift(1) / 100 / 252

    hist = {n: build_sleeve(n, c).weights_history(closes) for n, c in settings.sleeves.items()}
    alloc0 = {n: c.allocation for n, c in settings.sleeves.items()}
    hist2 = {n: h for n, h in hist.items() if n != DROP}
    kept = sum(alloc0[n] for n in hist2)
    alloc2 = {n: alloc0[n] * BUDGET / kept for n in hist2}
    alloc3 = risk_allocations(hist2, closes, alloc2)

    targets = {
        "S0 V3 book": apply_risk_limits(combine_history(hist, alloc0), settings.risk),
        "S2 drop RSI(2)": apply_risk_limits(combine_history(hist2, alloc2), settings.risk),
        "S3 size by risk": apply_risk_limits(combine_dynamic(hist2, alloc3), settings.risk),
    }
    rets = {}
    for name, tg in targets.items():
        eq = R.run_targets(tg, bars, START, settings).equity
        rets[name] = eq.pct_change().dropna()
    gross3 = targets["S3 size by risk"].abs().sum(axis=1).shift(1)
    rets["S4 1.5x leverage"] = levered(rets["S3 size by risk"], gross3, rf)
    # Added after S3 failed (NOT pre-registered): the same leverage on S2.
    gross2 = targets["S2 drop RSI(2)"].abs().sum(axis=1).shift(1)
    rets["S4b 1.5x on S2 (post hoc)"] = levered(rets["S2 drop RSI(2)"], gross2, rf)
    spy = closes["SPY"].pct_change().loc[START:].dropna()

    steps = pd.DataFrame(
        [row("SPY buy & hold", spy, rf, HALVES)] + [row(n, r, rf, HALVES) for n, r in rets.items()]
    ).set_index("step")
    sharpes = ("Sharpe", "Sharpe_h1", "Sharpe_h2")
    steps.loc["S2 drop RSI(2)", "PASS"] = beats(
        steps, "S2 drop RSI(2)", "S0 V3 book", ["Sharpe"], 1
    )
    steps.loc["S3 size by risk", "PASS"] = beats(
        steps, "S3 size by risk", "S2 drop RSI(2)", sharpes
    )
    steps.loc["S4 1.5x leverage", "PASS"] = (
        beats(steps, "S4 1.5x leverage", "S3 size by risk", ("CAGR_h1", "CAGR_h2"))
        and steps.loc["S4 1.5x leverage", "max_DD"] >= -0.20
    )

    alloc_m = alloc3.loc[START:].groupby(alloc3.loc[START:].index.to_period("M")).last()
    borrowed = (LEVERAGE * gross3 - 1).clip(lower=0).loc[START:]

    r_orb, r_q, orb_x, q_lev = intraday_returns()
    idx = rets["S3 size by risk"].loc[OV_START:].index
    ov = pd.DataFrame(
        {
            "S3": rets["S3 size by risk"].reindex(idx),
            "S4": rets["S4 1.5x leverage"].reindex(idx),
            "S4b": rets["S4b 1.5x on S2 (post hoc)"].reindex(idx),
            "ORB": r_orb.reindex(idx).fillna(0.0),
            "QQQ noise": r_q.reindex(idx).fillna(0.0),
            "SPY": spy.reindex(idx),
        }
    )
    combos = {
        "SPY buy & hold": ov["SPY"],
        "ORB alone": ov["ORB"],
        "QQQ noise alone": ov["QQQ noise"],
        "S3 book": ov["S3"],
        "S3 + ORB + QQQ noise": ov["S3"] + ov["ORB"] + ov["QQQ noise"],
        "S4 book (1.5x)": ov["S4"],
        "S4 + ORB": ov["S4"] + ov["ORB"],
        "S4 + QQQ noise": ov["S4"] + ov["QQQ noise"],
        "S4 + ORB + QQQ noise": ov["S4"] + ov["ORB"] + ov["QQQ noise"],
        "S4b book (post hoc)": ov["S4b"],
        "S4b + ORB + QQQ noise (post hoc)": ov["S4b"] + ov["ORB"] + ov["QQQ noise"],
    }
    overlay = pd.DataFrame([row(n, r, rf, OV_HALVES) for n, r in combos.items()]).set_index("step")
    for book, full in (
        ("S3 book", "S3 + ORB + QQQ noise"),
        ("S4 book (1.5x)", "S4 + ORB + QQQ noise"),
    ):
        overlay.loc[full, "PASS"] = beats(overlay, full, book, sharpes)

    # Sensitivity (reported, not a test): the intraday edges at a share of their backtest mean.
    haircut = []
    for keep in (1.0, 0.5, 0.0):
        adj = {k: ov[k] - (1 - keep) * ov[k].mean() for k in ("ORB", "QQQ noise")}
        r = ov["S4"] + adj["ORB"] + adj["QQQ noise"]
        haircut.append(row(f"S4 + both, intraday edge x{keep:g}", r, rf, OV_HALVES))
    haircut = pd.DataFrame(haircut).set_index("step")

    gross_ix = (LEVERAGE * gross3).reindex(idx).ffill()
    total_x = gross_ix + orb_x.reindex(idx).fillna(0) + q_lev.reindex(idx).fillna(0)

    fmt = {"float_format": lambda v: f"{v:,.3f}"}
    with pd.option_context("display.width", 240, "display.max_columns", 20):
        print("== Daily-book steps, 2008-2026 ($15k, $0 commission) ==")
        print(steps.to_string(**fmt))
        print("\nS3 allocations (yearly averages of month-end values):")
        print(alloc_m.groupby(alloc_m.index.year).mean().round(2).to_string())
        print(
            f"\nS4 borrowed share of equity: mean {borrowed.mean():.1%}, max {borrowed.max():.1%}"
        )
        print(f"\n== Intraday overlays, {idx[0].date()} to {idx[-1].date()} ==")
        print(overlay.to_string(**fmt))
        print("\nSensitivity: ORB and QQQ noise at a share of their backtest edge")
        print(haircut.to_string(**fmt))
        print("\nCorrelation of daily returns:")
        print(ov[["S4", "ORB", "QQQ noise", "SPY"]].corr().round(2).to_string())
        print(
            f"\nIntraday gross (x equity): mean {total_x.mean():.2f}, "
            f"95th pct {total_x.quantile(0.95):.2f}, max {total_x.max():.2f} (IBKR cap 4x)"
        )
    if args.save:
        steps.to_csv(HERE / "steps.csv", float_format="%.4f")
        overlay.to_csv(HERE / "overlay.csv", float_format="%.4f")
        haircut.to_csv(HERE / "haircut.csv", float_format="%.4f")
        alloc_m.to_csv(HERE / "allocations_monthly.csv", float_format="%.4f")
        ov.corr().to_csv(HERE / "overlay_correlations.csv", float_format="%.3f")
        print("\nsaved CSVs to", HERE)


if __name__ == "__main__":
    main()
