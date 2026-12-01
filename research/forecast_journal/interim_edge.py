"""Interim look at the v1 journal (2026-11-30): QQQ 1-day calls, s_t x r_QQQ vs baselines.

Also splits the mean into the directional lean and timing, and runs an exact permutation test:
every way to place the same number of up calls on the same days.
Run from the repo root: uv run python research/forecast_journal/interim_edge.py
"""

import itertools

import numpy as np
import pandas as pd

fc = pd.read_csv("data/journal/scored_forecasts.csv", dtype={"date": str})
q = fc[(fc.ticker == "QQQ") & (fc.horizon_days == 1) & fc.ret.notna()].copy()
q["s"] = np.where(q.direction == "up", 1, -1)
q["strat"] = q.s * q.ret  # = the scorecard's `edge`
px = pd.read_parquet("data/bars/QQQ.parquet")["close"]
px.index = pd.to_datetime(px.index).tz_localize(None).normalize()
q["today"] = [px.pct_change().loc[pd.Timestamp(d)] for d in q.date]  # forecast day's own move
q["ret5_before"] = [px.loc[: pd.Timestamp(d)].iloc[-1] / px.loc[: pd.Timestamp(d)].iloc[-6] - 1
                    for d in q.date]  # fmt: skip


def stats(x, name: str) -> None:
    x = np.asarray(x, float)
    n, m, sd = len(x), x.mean(), x.std(ddof=1)
    t = m / (sd / np.sqrt(n))
    cum = np.prod(1 + x) - 1
    print(f"{name:<34} mean {m * 100:+.2f}%/day  t {t:+.2f}  hit {np.mean(x > 0):.0%}  "
          f"compounded {cum * 100:+.1f}%")  # fmt: skip


show = q[["date", "direction", "ret", "strat", "today"]].copy()
for c in ("ret", "strat", "today"):
    show[c] = (show[c] * 100).round(2)
print(show.to_string(index=False))
n = len(q)
print(f"\nn = {n} days, {int((q.s == 1).sum())} up calls, {int((q.s == -1).sum())} down calls")
stats(q.strat, "v1 s_t x r_QQQ")
stats(q.ret, "always long QQQ")
stats(-q.ret, "always short QQQ")
stats(np.sign(q.today) * q.ret, "momentum (same as today's move)")
stats(-np.sign(q.today) * q.ret, "reversal (against today's move)")
stats(np.sign(q.ret5_before) * q.ret, "5-day trend")
best_first = q.strat.sort_values(ascending=False)
stats(best_first.iloc[1:], "v1 without its best day")
stats(best_first.iloc[2:], "v1 without its best 2 days")

# mean(s r) = mean(s) mean(r) (directional lean) + the rest (timing)
lean = q.s.mean() * q.ret.mean()
print(f"\nlean part {lean * 100:+.2f}%/day, timing part {(q.strat.mean() - lean) * 100:+.2f}%/day")
k, rets, obs = int((q.s == 1).sum()), q.ret.to_numpy(), q.strat.mean()
vals = []
for ups in itertools.combinations(range(n), k):
    s = -np.ones(n)
    s[list(ups)] = 1
    vals.append((s * rets).mean())
vals = np.array(vals)
print(f"permutation (same {k} up / {n - k} down mix, all {len(vals)} arrangements): "
      f"p = {(vals >= obs - 1e-12).mean():.3f}; random mix averages {vals.mean() * 100:+.2f}%/day")
need_small = int((2 * q.ret.std() / 0.001) ** 2)
need_obs = int((2 * q.strat.std() / obs) ** 2)
print(f"QQQ daily vol here {q.ret.std() * 100:.2f}%; days for t = 2 at a 0.1%/day edge: "
      f"{need_small}, at the observed edge: {need_obs}")  # fmt: skip
