"""How much cash one QQQ 1DTE ~1 sd ITM contract a day needs so a losing streak doesn't empty it.

The journal trade's option arm: one contract per run, held to the next session (round-5 option
model of compare_all.py: per-ticker quote calibration; "vrp15" = options at 1.15x realized vol
is the base case, "raw" = VXN pricing the optimistic end). Trades are one per day in history
order, the forecaster is right with probability q, P&L adds up (no resizing). For each q:
the 95th/99th percentile of the worst peak-to-trough drawdown over 1 year (252 trades) and over
the whole ~5-year sample, and the premium of one contract at today's price.
Run from the repo root: uv run python research/short_dte_spreads/account_size.py
"""

from __future__ import annotations

import compare_all as ca
import numpy as np


def worst_drawdowns(d_right, d_wrong, q, length, n_paths=2000, seed=0):
    rng = np.random.default_rng(seed)
    n = len(d_right)
    out = []
    for _ in range(n_paths):
        start = rng.integers(0, n - length + 1)
        dr, dw = d_right[start : start + length], d_wrong[start : start + length]
        pnl = np.where(rng.random(length) < q, dr, dw)
        eq = np.concatenate([[0.0], np.cumsum(pnl)])
        out.append((np.maximum.accumulate(eq) - eq).max())
    return np.array(out)


if __name__ == "__main__":
    by_mode = ca.option_by_mode("QQQ", "1DTE")
    key = ("ITM 1sd", "hold")
    print("QQQ 1DTE ~1 sd ITM call/put, one contract a day, held to the next session")
    for mode in ("vrp15", "raw"):
        dr, dw = by_mode[mode][key]
        lost = np.median(-np.minimum(dw, 0))
        worst = min(dr.min(), dw.min())
        print(f"\n== pricing {mode} (median loss on a wrong day ${lost:,.0f}, "
              f"worst single trade ${worst:,.0f})")  # fmt: skip
        for q in (0.50, 0.55, 0.60):
            yr = worst_drawdowns(dr, dw, q, 252)
            full = worst_drawdowns(dr, dw, q, len(dr), n_paths=500)
            mean = 252 * (q * dr.mean() + (1 - q) * dw.mean())
            print(
                f"  q={q:.2f}: expected ${mean:+,.0f}/yr | worst drawdown in a year: median "
                f"${np.median(yr):,.0f}, 95% ${np.percentile(yr, 95):,.0f}, 99% "
                f"${np.percentile(yr, 99):,.0f} | over ~5 years: 95% "
                f"${np.percentile(full, 95):,.0f}"
            )
