"""Exactly one SPY/QQQ 1DTE contract every day on a $5k account (no compounding, no resizing).

Dollar P&L per day = R x that day's premium, rescaled to today's price level (SPY $720, QQQ $650),
so 2021 trades count at today's contract size. Per forecaster draw: yearly P&L, worst drawdown in
dollars, and how often the account falls to $2,500 or to $0 within the 5 years.
Run from the repo root: uv run python research/short_dte_spreads/one_contract_fixed.py [--iv vix]
"""

import itm_stops as m
import numpy as np

PRICE = {"SPY": 720.0, "QQQ": 650.0}
START = 5000.0


def dollars(p, right, depth, rule, k_sig, price):
    r, _, cost = m.trade_r(p, right, depth, rule, k_sig)
    return r * cost / p["s0"] * price * 100  # P&L of one contract at today's size


def fixed_sim(pc, pp, up, q, n_paths=1000, seed=0):
    rng = np.random.default_rng(seed)
    yrs = len(up) / 252
    yearly, mdd, half, ruin = [], [], [], []
    for _ in range(n_paths):
        call_up = np.where(rng.random(len(up)) < q, up, ~up)
        eq = START + np.cumsum(np.where(call_up, pc, pp))
        yearly.append((eq[-1] - START) / yrs)
        peak = np.maximum.accumulate(np.concatenate([[START], eq]))[1:]
        mdd.append((eq - peak).min())
        half.append(eq.min() <= START / 2)
        ruin.append(eq.min() <= 0)
    return np.median(yearly), np.median(mdd), np.mean(half), np.mean(ruin)


if __name__ == "__main__":
    for tk in ("SPY", "QQQ"):
        p = m.paths(tk)
        up = p["s1"] > p["s0"]
        print(f"== {tk}: one contract a day, {len(up)} days, IV mode {m.IV_MODE} ==")
        for depth, dname in ((0.0, "ATM"), (1.0, "ITM 1sd")):
            for rule, k_sig, label in (("hold", 0.0, "hold"), ("stop", 0.5, "stop 0.5sd")):
                pc = dollars(p, "C", depth, rule, k_sig, PRICE[tk])
                pp = dollars(p, "P", depth, rule, k_sig, PRICE[tk])
                line = f"  {dname:8s} {label:10s}"
                for q in (0.50, 0.55, 0.60):
                    yr, dd, half, ruin = fixed_sim(pc, pp, up, q)
                    line += (f" | q={q:.2f}: ${yr:+6,.0f}/yr, worst DD ${dd:,.0f}, "
                             f"hit $2.5k {half:.0%}, hit $0 {ruin:.0%}")  # fmt: skip
                print(line)
