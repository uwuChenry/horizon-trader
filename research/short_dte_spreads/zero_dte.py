"""0DTE ATM / ITM long calls and puts bought at 9:35 ET and sold at 15:50 ET the same day.

Same option model as itm_stops.py (Black-Scholes extrinsic scaled to our snapshot quotes), with:
- implied vol from the PREVIOUS close (VIX/VXN, times the VIX1D/VIX ratio in "1d" mode), since
  today's close isn't known at 9:35;
- entry half-spread doubled (spreads are wider in the first minutes), exit at the 15:50 bar's open
  for the model value with 10 minutes left;
- shares baseline: long/short 9:35 to 15:50 at $5k costs.
Part B checks the journal's 1-day calls against the open-to-15:50 move of the day they target.
Part C splits SPY/QQQ returns into overnight and 9:30-16:00 since Nov 2021.
Run from the repo root: uv run python research/short_dte_spreads/zero_dte.py [--iv vix] [--intraday]
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import itm_stops as m
import numpy as np
import pandas as pd

from horizon_trader.intraday.market_momentum import SESSION, load_bars

REPO = Path(__file__).resolve().parents[2]
ENTRY_J, EXIT_J = 5, 380  # 9:35 and 15:50 bar opens
PRICE = {"SPY": 720.0, "QQQ": 650.0}
# Overnight share of daily variance, SPY 0.347 / QQQ 0.351 over the Massive sample (0.30-0.48 by
# year). "--intraday" prices 9:35 options at sqrt(1 - 0.35) = 0.81x the day's vol: the cheapest,
# most buyer-friendly assumption here, since the market may not discount the overnight part.
OVERNIGHT_VAR_SHARE = 0.35
INTRADAY = "--intraday" in sys.argv


def paths_0dte(ticker: str):
    minute, daily = load_bars(ticker)
    w = m.wide(minute)
    full = (w["close"].notna().sum(axis=1) == SESSION).to_numpy()
    dates = w["close"].index[full]
    ivname = "^VIX" if ticker == "SPY" else "^VXN"
    prev = m.DAILY.shift(1)  # previous session's closes
    iv = prev[ivname].reindex(dates).to_numpy() / 100
    if m.IV_MODE == "1d":
        iv = iv * np.interp(prev["^VIX"].reindex(dates).to_numpy(), m.G_VIX, m.G_RATIO)
    if INTRADAY:  # the overnight share of daily variance is already realized by 9:35
        iv = iv * math.sqrt(1 - OVERNIGHT_VAR_SHARE)
    ok = ~np.isnan(iv)
    seg = {k: w[k].loc[dates[ok]].to_numpy()[:, ENTRY_J:EXIT_J] for k in ("open", "high", "low")}
    s_exit = w["open"].loc[dates[ok]].to_numpy()[:, EXIT_J]
    rem = (SESSION - np.arange(ENTRY_J, EXIT_J)) / SESSION
    return dict(t0=dates[ok], s0=seg["open"][:, 0], s1=s_exit, iv=iv[ok], rem=rem, **seg)


def trade_0dte(p, right: str, depth: float, k_sig: float | None):
    """R per day; k_sig = None holds to 15:50, else stop k daily sigmas against."""
    s0, iv, rem = p["s0"], p["iv"], p["rem"]
    sgn = 1 if right == "C" else -1
    k = np.round(s0 * (1 - sgn * depth * iv * np.sqrt(rem[0] / 252)))
    mid0, m0 = m.value(s0, k, rem[0], iv, right)
    cost = mid0 + 2 * m.half_spread(m0, right) + m.FEE
    rem_exit = (SESSION - EXIT_J) / SESSION
    v1, m1 = m.value(p["s1"], k, rem_exit, iv, right)
    exit_val = np.maximum(v1 - m.half_spread(m1, right) - m.FEE, 0)
    stopped = np.zeros(len(s0), bool)
    if k_sig is not None:
        adverse = p["low"] if right == "C" else p["high"]
        lvl = (s0 - sgn * k_sig * iv / math.sqrt(252) * s0)[:, None]
        hit = sgn * (adverse - lvl) <= 0
        stopped = hit.any(1)
        r_, i_ = np.nonzero(stopped)[0], hit.argmax(1)[stopped]
        opn = p["open"][r_, i_]
        x = np.where(sgn * (opn - lvl[r_, 0]) < 0, opn, lvl[r_, 0])
        v, mm = m.value(x, k[r_], rem[i_], iv[r_], right)
        exit_val[r_] = np.maximum(v - m.half_spread(mm, right) - m.FEE, 0)
    return (exit_val - cost) / cost, stopped, cost


def part_a():
    for tk in ("SPY", "QQQ"):
        p = paths_0dte(tk)
        up = p["s1"] > p["s0"]
        move = p["s1"] / p["s0"] - 1
        cost = 1.5e-4
        be_sh = 0.5 + cost / (2 * np.abs(move).mean())
        print(f"\n===== {tk} 0DTE, 9:35 -> 15:50, {len(up)} days {p['t0'][0].date()} to "
              f"{p['t0'][-1].date()}, IV {m.IV_MODE}{' x intraday' if INTRADAY else ''}; "
              f"up {up.mean():.1%}, "
              f"mean |move| {np.abs(move).mean():.2%}")  # fmt: skip
        print(
            f"  shares 1x long/short: breakeven q {be_sh:.3f}; "
            f"q=0.55 earns {(0.1 * np.abs(move).mean() - cost) * 252:+.1%}/yr before compounding"
        )
        rows = []
        for depth, dname in ((0.0, "ATM"), (0.5, "ITM 0.5sd"), (1.0, "ITM 1sd")):
            for k_sig, ename in ((None, "hold to 15:50"), (0.5, "stop 0.5sd")):
                rc, sc, cc = trade_0dte(p, "C", depth, k_sig)
                rp, sp, cp = trade_0dte(p, "P", depth, k_sig)
                r_right, r_wrong = np.where(up, rc, rp), np.where(up, rp, rc)
                be = -r_wrong.mean() / (r_right.mean() - r_wrong.mean())
                prem = np.mean((cc + cp) / 2 / p["s0"])
                pnl_c = rc * cc / p["s0"] * PRICE[tk] * 100  # one contract at today's size
                pnl_p = rp * cp / p["s0"] * PRICE[tk] * 100
                d_right, d_wrong = np.where(up, pnl_c, pnl_p), np.where(up, pnl_p, pnl_c)
                row = dict(
                    strike=dname,
                    exit=ename,
                    premium_today=prem * PRICE[tk] * 100,
                    right_R=r_right.mean(),
                    wrong_R=r_wrong.mean(),
                    stopped_when_right=np.where(up, sc, sp).mean(),
                    breakeven_q=be,
                )
                for q in (0.50, 0.55, 0.60):
                    row[f"$/yr@{q:.2f}"] = 252 * (q * d_right.mean() + (1 - q) * d_wrong.mean())
                row["$sd/yr"] = math.sqrt(252) * np.concatenate([d_right, d_wrong]).std()
                rows.append(row)
        t = pd.DataFrame(rows)
        print(t.to_string(index=False, float_format=lambda v: f"{v:,.3f}" if abs(v) < 10 else
                          f"{v:,.0f}"))  # fmt: skip


def part_b():
    fc = pd.read_csv(REPO / "data/journal/scored_forecasts.csv", parse_dates=["date", "exit_date"])
    fc = fc[(fc.horizon_days == 1) & fc.exit_date.notna()]
    rows = []
    for tk in ("SPY", "QQQ"):
        w = m.wide(load_bars(tk)[0])
        for _, f in fc[fc.ticker == tk].iterrows():
            if f.exit_date not in w["open"].index:
                continue
            o, c = w["open"].loc[f.exit_date, ENTRY_J], w["open"].loc[f.exit_date, EXIT_J]
            say_up = f.direction == "up"
            rows.append(dict(date=f.date.date(), tk=tk, dir=f.direction, cc_hit=int(f.hit),
                             oc_ret=c / o - 1, oc_hit=int((c > o) == say_up)))  # fmt: skip
    b = pd.DataFrame(rows)
    print("\n== Part B: journal 1-day calls vs the target day's 9:35 -> 15:50 move ==")
    print(b.to_string(index=False, float_format=lambda v: f"{v:+.4f}"))
    print(
        f"close-to-close hit {b.cc_hit.mean():.0%}, open-to-15:50 hit {b.oc_hit.mean():.0%} "
        f"(n={len(b)}, {b.date.nunique()} days)"
    )


def part_c():
    print("\n== Part C: where the return came from, Nov 2021 onward (Massive daily, unadjusted) ==")
    for tk in ("SPY", "QQQ"):
        d = load_bars(tk)[1].drop_duplicates("date", keep="last").set_index("date").sort_index()
        d = d[d.index >= "2021-11-01"]
        night = np.log(d.open / d.close.shift(1)).dropna()
        day = np.log(d.close / d.open).loc[night.index]
        yrs = len(night) / 252
        print(
            f"  {tk}: overnight {math.exp(night.sum() / yrs) - 1:+.1%}/yr "
            f"(up {(night > 0).mean():.0%} of nights), 9:30-16:00 "
            f"{math.exp(day.sum() / yrs) - 1:+.1%}/yr (up {(day > 0).mean():.0%} of days); "
            f"overnight includes ex-dividend drops"
        )


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    part_a()
    part_b()
    part_c()
