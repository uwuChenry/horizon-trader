"""Real 1DTE extrinsic value (mid - intrinsic) vs flat Black-Scholes at VIX/VXN, by moneyness.

Used by itm_stops.py to scale model extrinsic to what the market actually charges.
Run from the repo root: uv run python research/short_dte_spreads/extrinsic_check.py
"""

import math
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars

_erf = np.frompyfunc(math.erf, 1, 1)


def ndtr(x):
    """Standard normal CDF, vectorized (no scipy in this environment)."""
    return 0.5 * (1 + _erf(np.asarray(x, dtype=float) / math.sqrt(2)).astype(float))


REPO = Path(__file__).resolve().parents[2]
BINS = {"OTM 0.5": (-0.75, -0.25), "ATM": (-0.25, 0.25), "ITM 0.5": (0.25, 0.75),
        "ITM 1.0": (0.75, 1.25)}  # fmt: skip
c = load_bars(["SPY", "QQQ", "^VIX", "^VXN"])["close"]


def bs(s, k, sig, t, right):
    sd = sig * np.sqrt(t)
    d1 = (np.log(s / k) + 0.5 * sd * sd) / sd
    call = s * ndtr(d1) - k * ndtr(d1 - sd)
    return call if right == "C" else call - s + k


rows = []
for p in sorted((REPO / "data/ibkr/options").glob("2026-11-*/*.parquet")):
    tk, day = p.stem, p.parent.name
    if tk not in ("SPY", "QQQ") or day not in c.index.strftime("%Y-%m-%d"):
        continue
    d = pd.read_parquet(p)
    e = sorted(d.expiry.unique())[0]
    d = d[(d.expiry == e) & d.bid.notna() & d.ask.notna() & (d.ask > 0)]
    spot = float(d["spot"].iloc[0]) if "spot" in d else float(d.und_price.dropna().iloc[0])
    iv = float(c.loc[day, "^VIX" if tk == "SPY" else "^VXN"]) / 100
    t = (max(np.busday_count(day, pd.Timestamp(e).date()), 1) + 25 / 390) / 252
    sd = iv * math.sqrt(t)
    for r in ("C", "P"):
        x = d[d.right == r]
        intr = np.maximum(spot - x.strike, 0) if r == "C" else np.maximum(x.strike - spot, 0)
        m = ((spot - x.strike) if r == "C" else (x.strike - spot)) / (spot * sd)
        ext_mkt = (x.bid + x.ask) / 2 - intr
        ext_bs = bs(spot, x.strike.values, iv, t, r) - intr
        rows.append(pd.DataFrame(dict(day=day, tk=tk, r=r, m=m, mkt=ext_mkt, bs=ext_bs,
                                      half_spread=(x.ask - x.bid) / 2)))  # fmt: skip
df = pd.concat(rows)


def ratios(tk: str | None = None) -> dict[tuple[str, str], float]:
    """Market / model extrinsic by (right, moneyness bin), over days; one ticker or both pooled.
    Per ticker matters: QQQ's 1DTE options trade richer against VXN (ATM 1.0x) than SPY's
    against VIX (ATM 0.86x), so pooling made QQQ options too cheap and SPY's too dear."""
    d = df if tk is None else df[df.tk == tk]
    out = {}
    for r in ("C", "P"):
        for name, (lo, hi) in BINS.items():
            g = d[(d.r == r) & (d.m > lo) & (d.m <= hi)]
            out[(r, name)] = g.mkt.sum() / g.bs.sum()
    return out


if __name__ == "__main__":
    for r in ("C", "P"):
        for name, (lo, hi) in BINS.items():
            g = df[(df.r == r) & (df.m > lo) & (df.m <= hi)]
            print(f"{r} {name:8s} n={len(g):4d}  extrinsic mkt ${g.mkt.mean():.2f}  "
                  f"BS ${g.bs.mean():.2f}  ratio {g.mkt.sum() / g.bs.sum():.2f}  "
                  f"half-spread ${g.half_spread.median():.3f}")  # fmt: skip
