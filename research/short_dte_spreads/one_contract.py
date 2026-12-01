"""What one SPY/QQQ 1DTE contract a day does to a $5k account (premium = fixed share of equity).

Run from the repo root: uv run python research/short_dte_spreads/one_contract.py [--iv vix]
"""

import itm_stops as m

PRICE = {"SPY": 720.0, "QQQ": 650.0}  # roughly today's prices, to size one contract
for tk in ("SPY", "QQQ"):
    p = m.paths(tk)
    print(f"== {tk} (IV mode {m.IV_MODE}) ==")
    for depth, dname in ((0.0, "ATM"), (1.0, "ITM 1sd")):
        for rule, k_sig, label in (("hold", 0.0, "hold"), ("stop", 0.5, "stop 0.5sd")):
            s, rc, rp, up = m.summarize(p, depth, rule, k_sig)
            prem = s["prem_pct_spot"] / 100 * PRICE[tk] * 100
            f = prem / 5000
            line = f"  {dname:8s} {label:10s} premium ${prem:4.0f} = {f:.0%} of $5k"
            for q in (0.55, 0.60):
                c, sh, dd = m.sim(p["t0"], rc, rp, up, q, f)
                line += f" | q={q:.2f}: CAGR {c:+.0%} max DD {dd:.0%}"
            print(line)
