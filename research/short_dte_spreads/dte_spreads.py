"""1DTE debit spreads (1:1 and 1:2 reward:risk) on SPY/QQQ in the forecast journal's direction.

Part 1 replays the journal's 1-day calls on our real 15:35 ET option snapshots (ask in, bid out,
$0.65/contract/leg, settled at the next close), next to always-down and always-up controls.
Part 2 prices the same spreads on 2008-2026 off the real 1DTE implied-probability curve
(skew_check.py, strikes in VIX/VXN sigmas) and a synthetic forecaster that is right with
probability q, independent of the move's size, to show what accuracy beats buy-and-hold.

Run from the repo root: uv run python research/short_dte_spreads/dte_spreads.py
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars

REPO = Path(__file__).resolve().parents[2]
FEE = 0.65  # per contract per leg (IBKR options, entry only; spread settles at expiry)
MAX_W = 5.0  # narrow spreads, so one spread fits a $5k account
RATIOS = ((1 / 2, "1:1"), (1 / 3, "1:2"))  # debit / width

close = load_bars(["SPY", "QQQ", "^VIX", "^VXN"])["close"]


def pick_spread(chain: pd.DataFrame, spot: float, right: str, ratio: float):
    """Long/short strikes (same right) with width <= MAX_W and debit/width closest to `ratio`,
    ties broken by the midpoint closest to spot. Debit = ask(long) - bid(short)."""
    c = chain[(chain.right == right) & chain.bid.notna() & chain.ask.notna() & (chain.ask > 0)]
    c = c.set_index("strike").sort_index()
    best = None
    for k1, r1 in c.iterrows():
        for k2, r2 in c.iterrows():
            w = (k2 - k1) if right == "C" else (k1 - k2)
            if w <= 0 or w > MAX_W:
                continue
            debit = r1.ask - r2.bid
            if debit <= 0:
                continue
            score = (abs(debit / w - ratio), abs((k1 + k2) / 2 - spot))
            if best is None or score < best[0]:
                best = (score, k1, k2, w, debit)
    return best


def part1(force: str | None = None) -> pd.DataFrame:
    """Journal 1-day calls (or a forced direction) as 1DTE spreads on the real snapshots."""
    fc = pd.read_csv(REPO / "data/journal/scored_forecasts.csv", parse_dates=["date", "exit_date"])
    fc = fc[(fc.horizon_days == 1) & fc.exit_date.notna()]
    rows = []
    for ratio, label in RATIOS:
        for _, f in fc.iterrows():
            p = REPO / f"data/ibkr/options/{f.date:%Y-%m-%d}/{f.ticker}.parquet"
            if not p.exists() or f.exit_date not in close.index:
                continue
            d = pd.read_parquet(p)
            d = d[d.expiry == f"{f.exit_date:%Y%m%d}"]
            if d.empty:
                continue
            spot = float(d["spot"].iloc[0]) if "spot" in d else float(d.und_price.dropna().iloc[0])
            direction = force or f.direction
            right = "C" if direction == "up" else "P"
            pick = pick_spread(d, spot, right, ratio)
            if pick is None:
                continue
            _, k1, k2, w, debit = pick
            s1 = float(close.loc[f.exit_date, f.ticker])
            if math.isnan(s1):  # exit close not in the bar cache yet
                continue
            val = min(max((s1 - k1) if right == "C" else (k1 - s1), 0.0), w)
            risk = debit * 100 + 2 * FEE
            pnl = val * 100 - risk
            rows.append(
                dict(
                    rr=label,
                    date=f.date.date(),
                    tk=f.ticker,
                    dir=direction,
                    k1=k1,
                    k2=k2,
                    w=w,
                    debit=round(debit, 2),
                    spot=round(spot, 2),
                    s1=round(s1, 2),
                    pnl=round(pnl, 0),
                    R=round(pnl / risk, 2),
                )
            )
    return pd.DataFrame(rows)


def market_curve():
    """Pooled SPY+QQQ real 1DTE P(S_T > K) vs strike in index-vol sigmas, from the snapshots."""
    import skew_check  # builds skew_check.df on import

    df = skew_check.df
    df = df.assign(b=pd.cut(df.m, np.arange(-1.5, 1.51, 0.1)))
    g = df.groupby("b", observed=True).agg(m=("m", "mean"), p=("p_mkt", "mean"))
    return g.m.values, np.minimum.accumulate(g.p.values)  # forced monotone decreasing


def part2(ticker: str, ivname: str, ratio: float, curve, start="2008-01-01"):
    """Spread priced at the real market's implied probability: debit = ratio * W + ~2c + fees."""
    m_grid, p_grid = curve
    df = pd.DataFrame({"s": close[ticker], "iv": close[ivname] / 100}).dropna()
    df = df[df.index >= start]
    s0, iv, s1 = df.s.values[:-1], df.iv.values[:-1], df.s.values[1:]
    sd = iv * math.sqrt(1 / 252)
    # midpoint strike where P(S_T > K) = ratio (calls) or P(S_T < K) = ratio (puts)
    m_call = np.interp(ratio, p_grid[::-1], m_grid[::-1])
    m_put = np.interp(1 - ratio, p_grid[::-1], m_grid[::-1])
    w = 0.005 * s0  # ~$3.6 on SPY at $720
    fric = (0.02 + 2 * FEE / 100) * s0 / 720  # bid/ask + commission per share, price-scaled
    debit = ratio * w + fric
    kc = s0 * (1 + m_call * sd) - w / 2  # long call strike
    kp = s0 * (1 + m_put * sd) + w / 2  # long put strike
    rc = (np.clip(s1 - kc, 0, w) - debit) / debit
    rp = (np.clip(kp - s1, 0, w) - debit) / debit
    return df.index[1:], rc, rp, s1 > s0, m_call, m_put


def sim(dates, rc, rp, up, q, f, n_paths=300, seed=0):
    """Median CAGR / Sharpe / max DD over forecaster draws, risking f of equity every day."""
    rng = np.random.default_rng(seed)
    yrs = (dates[-1] - dates[0]).days / 365.25
    cagr, sharpe, mdd = [], [], []
    for _ in range(n_paths):
        call_up = np.where(rng.random(len(up)) < q, up, ~up)  # forecast up -> call spread
        dr = f * np.where(call_up, rc, rp)
        eq = np.cumprod(1 + dr)
        cagr.append(eq[-1] ** (1 / yrs) - 1)
        sharpe.append(dr.mean() / dr.std() * math.sqrt(252))
        mdd.append((eq / np.maximum.accumulate(eq) - 1).min())
    return np.median(cagr), np.median(sharpe), np.median(mdd)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    print("== Part 1: journal 1-day calls as 1DTE debit spreads on real 15:35 ET quotes ==")
    print(part1().to_string(index=False))
    for force in (None, "down", "up"):
        j = part1(force)
        for rr, g in j.groupby("rr"):
            print(
                f"{force or 'journal':8s} {rr}: n={len(g)} days={g.date.nunique()} "
                f"win={(g.pnl > 0).mean():.0%} mean R={g.R.mean():+.2f} "
                f"total ${g.pnl.sum():+.0f} avg risk ${(g.debit * 100 + 2 * FEE).mean():.0f}"
            )

    curve = market_curve()
    print("\n== Part 2: 2008-2026, priced off the real 1DTE curve, forecaster right with prob q ==")
    print("curve m:", np.round(curve[0], 2))
    print("curve p:", np.round(curve[1], 3))
    for tk, ivn in (("SPY", "^VIX"), ("QQQ", "^VXN")):
        bh = close[tk].dropna()
        bh = bh[bh.index >= "2008-01-01"]
        yrs = (bh.index[-1] - bh.index[0]).days / 365.25
        dr = bh.pct_change().dropna()
        print(
            f"\n{tk} buy-and-hold: CAGR {(bh.iloc[-1] / bh.iloc[0]) ** (1 / yrs) - 1:.1%}, "
            f"Sharpe {dr.mean() / dr.std() * math.sqrt(252):.2f}, "
            f"maxDD {(bh / bh.cummax() - 1).min():.0%}; up days {(dr > 0).mean():.1%}"
        )
        for ratio, label in RATIOS:
            dates, rc, rp, up, mc, mp = part2(tk, ivn, ratio, curve)
            print(
                f"  {label} spread (call mid {mc:+.2f} sd, put mid {mp:+.2f} sd): "
                f"mean R always calls {rc.mean():+.3f}, always puts {rp.mean():+.3f}"
            )
            for q in (0.50, 0.55, 0.60, 0.65, 0.69, 0.75):
                r_right, r_wrong = np.where(up, rc, rp), np.where(up, rp, rc)
                mean_r = q * r_right.mean() + (1 - q) * r_wrong.mean()
                win = q * (r_right > 0).mean() + (1 - q) * (r_wrong > 0).mean()
                line = f"    q={q:.2f}: spread win {win:.0%}, mean R/trade {mean_r:+.3f}"
                for f in (0.02, 0.05):
                    c, sh, dd = sim(dates, rc, rp, up, q, f)
                    line += f" | risk {f:.0%}: CAGR {c:+.1%} Sh {sh:.2f} DD {dd:.0%}"
                print(line)
