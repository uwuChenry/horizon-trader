"""Real 1DTE implied P(S_T > K) (from adjacent-strike mid spreads) vs flat Black-Scholes at VIX.

Nearest expiry of each SPY/QQQ snapshot in data/ibkr/options; strikes in VIX (SPY) / VXN (QQQ)
sigmas. Run from the repo root: uv run python research/short_dte_spreads/skew_check.py
"""

import math
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars

REPO = Path(__file__).resolve().parents[2]
c = load_bars(["SPY", "QQQ", "^VIX", "^VXN"])["close"]


def N(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


rows, ivs = [], []
for p in sorted((REPO / "data/ibkr/options").glob("2026-11-*/*.parquet")):
    tk, day = p.stem, p.parent.name
    if tk not in ("SPY", "QQQ") or day not in c.index.strftime("%Y-%m-%d"):
        continue
    d = pd.read_parquet(p)
    e = sorted(d.expiry.unique())[0]
    d = d[(d.expiry == e) & d.bid.notna() & d.ask.notna() & (d.ask > 0)]
    spot = float(d["spot"].iloc[0]) if "spot" in d else float(d.und_price.dropna().iloc[0])
    iv = float(c.loc[day, "^VIX" if tk == "SPY" else "^VXN"]) / 100
    t = max(np.busday_count(day, pd.Timestamp(e).date()), 1) / 252
    atm = d.iloc[(d.strike - spot).abs().argsort()[:4]]
    ivs.append(dict(day=day, tk=tk, atm_iv=atm.iv.mean(), index_iv=iv))
    for r in ("C", "P"):
        x = d[d.right == r].set_index("strike").sort_index()
        mid = (x.bid + x.ask) / 2
        ks = x.index.values
        for a, b in zip(ks[:-1], ks[1:], strict=True):
            if b - a > 1.01:
                continue
            km = (a + b) / 2
            sd = iv * math.sqrt(t)
            p_bs = N(math.log(spot / km) / sd - 0.5 * sd)
            p_mkt = (mid[a] - mid[b]) / (b - a) if r == "C" else 1 - (mid[b] - mid[a]) / (b - a)
            rows.append(dict(day=day, tk=tk, r=r, m=(km / spot - 1) / sd, p_mkt=p_mkt, p_bs=p_bs))

df = pd.DataFrame(rows)
df = df[df.m.abs() < 1.5]
df["bin"] = pd.cut(df.m, [-1.5, -1, -0.5, -0.2, 0.2, 0.5, 1, 1.5])
if __name__ == "__main__":
    print("strike in VIX-sigmas from spot; P(S_T > strike): market (mid) vs flat BS")
    print(df.groupby(["tk", "bin"], observed=True)[["p_mkt", "p_bs"]].mean().round(3))
    print(pd.DataFrame(ivs).groupby("tk")[["atm_iv", "index_iv"]].mean().round(3))
