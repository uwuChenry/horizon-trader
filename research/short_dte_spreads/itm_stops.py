"""1DTE ATM / ITM long calls and puts in the forecast's direction, with and without stops.

Entry at 15:35 ET (open of that minute bar) on day t, expiry at day t+1's close. Paths are Massive
minute bars (unadjusted, which is what options settle on), Oct 2021 onward, SPY and QQQ. Option
value anywhere on the path = intrinsic + extrinsic, where extrinsic is Black-Scholes at VIX (SPY) /
VXN (QQQ) scaled by the ratio real-mid / model measured on our 1DTE snapshots
(extrinsic_check.py), and the half-spread by moneyness comes from the same snapshots. Entry pays
mid + half-spread + $0.65/contract; any exit before expiry gets mid - half-spread - $0.65; an
in-the-money option at expiry is sold at the close for intrinsic - half-spread - $0.65.

Exits: hold to expiry; stop when the underlying moves k daily sigmas against (k = 0.5, 1);
stop when the option loses half its entry mid; symmetric bracket (stop and target at k sigmas,
stop wins a tie inside one minute). A bar that opens beyond a level fills at its open (gaps).

A synthetic forecaster is right about the sign of (next close - entry price) with probability q,
independent of the path. R = premium paid (the most a trade can lose).
Run from the repo root: uv run python research/short_dte_spreads/itm_stops.py
"""

from __future__ import annotations

import math
import sys

import extrinsic_check as xc
import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars as load_daily
from horizon_trader.intraday.market_momentum import SESSION, load_bars

ENTRY_J = 365  # 15:35 ET bar
FEE = 0.65 / 100  # per share
RATIO = xc.ratios()
CENTERS = np.array([-0.5, 0.0, 0.5, 1.0])
NAMES = ["OTM 0.5", "ATM", "ITM 0.5", "ITM 1.0"]
HALF_SPREAD = {"C": np.array([0.01, 0.01, 0.03, 0.04]), "P": np.array([0.01, 0.015, 0.03, 0.08])}
DAILY = load_daily(["SPY", "QQQ", "^VIX", "^VXN"])["close"]
# 1-day implied vol vs VIX by VIX level (CBOE VIX1D / VIX, 2023-04 to 2026-11, 902 days):
# 0.78 below 15, 0.79 at 15-20, 0.91 at 20-25, 1.02 at 25-30, 1.19 above 30. The snapshot
# calibration window (2026-11-05 to 11-23) sat at 1.00, so "--iv 1d" scales VIX/VXN by
# g(VIX) / 1.00; "--iv vix" uses them raw (overprices 1-day options in calm markets).
G_VIX = np.array([12.5, 17.5, 22.5, 27.5, 35.0])
G_RATIO = np.array([0.782, 0.792, 0.907, 1.017, 1.193])
IV_MODE = "vix" if "--iv" in sys.argv and sys.argv[sys.argv.index("--iv") + 1] == "vix" else "1d"


def wide(minute: pd.DataFrame) -> dict[str, pd.DataFrame]:
    m = minute.copy()
    since = m["ts"] - m["date"].dt.tz_localize(m["ts"].dt.tz) - pd.Timedelta(hours=9.5)
    m["j"] = (since // pd.Timedelta(minutes=1)).astype(int)
    m = m[(m.j >= 0) & (m.j < SESSION)]
    out = {}
    for col in ("open", "high", "low", "close"):
        w = m.pivot_table(index="date", columns="j", values=col, aggfunc="last")
        out[col] = w.reindex(columns=range(SESSION))
    out["close"] = out["close"].ffill(axis=1)
    for col in ("open", "high", "low"):  # a missing minute = flat at the last close
        out[col] = out[col].fillna(out["close"])
    return out


def paths(ticker: str, horizon: int = 1):
    """Arrays (days x (25 + 390 * horizon)) for open/high/low from 15:35 on day t to the close
    `horizon` sessions later (1 = 1DTE, 2 = 2DTE)."""
    minute, daily = load_bars(ticker)
    w = wide(minute)
    dclose = daily.drop_duplicates("date", keep="last").set_index("date")["close"]
    full = w["close"].notna().sum(axis=1) == SESSION  # skip half days
    dates = w["close"].index[full.to_numpy()]
    legs = []  # (t, t+1, ..., t+horizon), all full sessions and consecutive (weekends allowed)
    for i in range(len(dates) - horizon):
        run = dates[i : i + horizon + 1]
        gaps = np.diff(run.values).astype("timedelta64[D]").astype(int)
        if (gaps <= 4).all() and run[0] in DAILY.index:
            legs.append(run)
    t0 = pd.DatetimeIndex([r[0] for r in legs])
    t1 = pd.DatetimeIndex([r[-1] for r in legs])
    seg = {k: np.hstack([w[k].loc[t0].to_numpy()[:, ENTRY_J:]]
                        + [w[k].loc[pd.DatetimeIndex([r[j] for r in legs])].to_numpy()
                           for j in range(1, horizon + 1)])
           for k in ("open", "high", "low")}  # fmt: skip
    rem_days = np.concatenate([(SESSION - np.arange(ENTRY_J, SESSION)) / SESSION + horizon]
                              + [(SESSION - np.arange(SESSION)) / SESSION + horizon - j
                                 for j in range(1, horizon + 1)])  # fmt: skip
    ivname = "^VIX" if ticker == "SPY" else "^VXN"
    iv = DAILY[ivname].reindex(t0).ffill().to_numpy() / 100
    if IV_MODE == "1d":
        iv = iv * np.interp(DAILY["^VIX"].reindex(t0).ffill().to_numpy(), G_VIX, G_RATIO)
    return dict(t0=t0, s0=seg["open"][:, 0], s1=dclose.reindex(t1).to_numpy(), iv=iv,
                rem=rem_days, **seg)  # fmt: skip


def value(x, k, rem_days, iv, right):
    """Option mid: intrinsic + BS extrinsic scaled by the snapshot ratio for its moneyness."""
    t = np.maximum(rem_days, 1e-6) / 252
    sd = iv * np.sqrt(t)
    d1 = (np.log(x / k) + 0.5 * sd * sd) / sd
    call = x * xc.ndtr(d1) - k * xc.ndtr(d1 - sd)
    intr = np.maximum(x - k, 0) if right == "C" else np.maximum(k - x, 0)
    ext = np.maximum((call if right == "C" else call - x + k) - intr, 0)
    m = ((x - k) if right == "C" else (k - x)) / (x * sd)
    ratio = np.interp(m, CENTERS, [RATIO[(right, n)] for n in NAMES])
    return intr + ratio * ext, m


def half_spread(m, right):
    return np.interp(m, CENTERS, HALF_SPREAD[right])


def trade_r(p, right: str, depth: float, exit_rule: str, k_sig: float = 0.0):
    """R per day for a long call/put `depth` VIX-sigmas in the money, under one exit rule."""
    s0, iv, rem = p["s0"], p["iv"], p["rem"]
    sgn = 1 if right == "C" else -1
    sd0 = iv * np.sqrt(rem[0] / 252)
    k = np.round(s0 * (1 - sgn * depth * sd0))
    mid0, m0 = value(s0, k, rem[0], iv, right)
    cost = mid0 + half_spread(m0, right) + FEE
    n, length = p["open"].shape
    # value at expiry (sold at the close if in the money)
    intr1 = np.maximum(sgn * (p["s1"] - k), 0)
    exit_val = np.where(intr1 > 0, intr1 - half_spread(np.full(n, 1.0), right) - FEE, 0.0)
    exit_val = np.maximum(exit_val, 0)
    stopped = np.zeros(n, bool)
    if exit_rule != "hold":
        adverse = p["low"] if right == "C" else p["high"]
        favour = p["high"] if right == "C" else p["low"]
        opn = p["open"]
        big = length + 1
        if exit_rule in ("stop", "bracket"):
            sig_d = iv / math.sqrt(252) * s0
            lvl = (s0 - sgn * k_sig * sig_d)[:, None]
            hit = (sgn * (adverse - lvl)) <= 0
            i_stop = np.where(hit.any(1), hit.argmax(1), big)
            x_stop = np.where(sgn * (opn - lvl) < 0, opn, lvl)  # gap through -> open
        else:  # premium stop: option mid at the bar's adverse extreme <= half the entry mid
            v_adv, _ = value(adverse, k[:, None], rem[None, :], iv[:, None], right)
            thr = 0.5 * mid0[:, None]
            hit = v_adv <= thr
            i_stop = np.where(hit.any(1), hit.argmax(1), big)
            x_stop = None
        if exit_rule == "bracket":
            tgt = (s0 + sgn * k_sig * sig_d)[:, None]
            hit_t = (sgn * (favour - tgt)) >= 0
            i_tgt = np.where(hit_t.any(1), hit_t.argmax(1), big)
            x_tgt = np.where(sgn * (opn - tgt) > 0, opn, tgt)
        else:
            i_tgt = np.full(n, big)
        rows = np.arange(n)
        use_stop = (i_stop < big) & (i_stop <= i_tgt)
        use_tgt = (i_tgt < big) & ~use_stop
        for mask, idx, xs in ((use_stop, i_stop, x_stop), (use_tgt, i_tgt, x_tgt if
                              exit_rule == "bracket" else None)):  # fmt: skip
            if not mask.any():
                continue
            r_, i_ = rows[mask], idx[mask]
            if xs is not None:
                x = xs[r_, i_]
                v, mm = value(x, k[r_], rem[i_], iv[r_], right)
            else:  # premium stop fills at the threshold, or the open's value if it gapped
                v_open, mm = value(opn[r_, i_], k[r_], rem[i_], iv[r_], right)
                v = np.minimum(v_open, 0.5 * mid0[r_])
            exit_val[r_] = np.maximum(v - half_spread(mm, right) - FEE, 0)
        stopped = use_stop
    return (exit_val - cost) / cost, stopped, cost


def summarize(p, depth, rule, k_sig, qs=(0.50, 0.55, 0.60, 0.65, 0.69)):
    rc, stop_c, cost_c = trade_r(p, "C", depth, rule, k_sig)
    rp, stop_p, cost_p = trade_r(p, "P", depth, rule, k_sig)
    up = p["s1"] > p["s0"]
    r_right, r_wrong = np.where(up, rc, rp), np.where(up, rp, rc)
    stop_right = np.where(up, stop_c, stop_p)
    be = -r_wrong.mean() / (r_right.mean() - r_wrong.mean())
    out = dict(
        prem_pct_spot=np.mean((cost_c + cost_p) / 2 / p["s0"]) * 100,
        right_R=r_right.mean(),
        wrong_R=r_wrong.mean(),
        stopped_when_right=stop_right.mean(),
        breakeven_q=be,
    )
    for q in qs:
        out[f"R@{q:.2f}"] = q * r_right.mean() + (1 - q) * r_wrong.mean()
    return out, rc, rp, up


def sim(dates, rc, rp, up, q, f, n_paths=300, seed=0):
    rng = np.random.default_rng(seed)
    yrs = (dates[-1] - dates[0]).days / 365.25
    cagr, sharpe, mdd = [], [], []
    for _ in range(n_paths):
        call_up = np.where(rng.random(len(up)) < q, up, ~up)
        dr = f * np.where(call_up, rc, rp)
        eq = np.cumprod(1 + dr)
        cagr.append(eq[-1] ** (1 / yrs) - 1)
        sharpe.append(dr.mean() / dr.std() * math.sqrt(252))
        mdd.append((eq / np.maximum.accumulate(eq) - 1).min())
    return np.median(cagr), np.median(sharpe), np.median(mdd)


VARIANTS = [("hold", 0.0), ("stop", 0.5), ("stop", 1.0), ("prem50", 0.0), ("bracket", 0.5),
            ("bracket", 1.0)]  # fmt: skip

if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(f"IV mode: {IV_MODE}")
    for tk in ("SPY", "QQQ"):
        p = paths(tk)
        adj = DAILY[tk].loc[p["t0"][0] : p["t0"][-1]].dropna()
        yrs = (adj.index[-1] - adj.index[0]).days / 365.25
        dr = adj.pct_change().dropna()
        print(f"\n===== {tk}: {len(p['t0'])} entries {p['t0'][0].date()} to {p['t0'][-1].date()}; "
              f"buy-and-hold CAGR {(adj.iloc[-1] / adj.iloc[0]) ** (1 / yrs) - 1:.1%}, "
              f"Sharpe {dr.mean() / dr.std() * math.sqrt(252):.2f}, "
              f"max DD {(adj / adj.cummax() - 1).min():.0%}; "
              f"next close above entry {np.mean(p['s1'] > p['s0']):.1%}")  # fmt: skip
        move = p["s1"] / p["s0"] - 1
        cost = 1.5e-4  # $5k round trip: 2 x $0.35 Tiered minimum (1.4 bp) + ~1c spread
        r_right, r_wrong = np.abs(move) - cost, -np.abs(move) - cost
        be = -r_wrong.mean() / (r_right.mean() - r_wrong.mean())
        yr55 = 0.1 * np.abs(move).mean() * 252 - cost * 252
        print(f"  shares 1x long/short to next close, mean |move| {np.abs(move).mean():.2%}, "
              f"breakeven q {be:.3f}; q=0.55 earns {yr55:+.1%}/yr before compounding")  # fmt: skip
        rows, keep = [], {}
        for depth, dname in ((0.0, "ATM"), (0.5, "ITM 0.5sd"), (1.0, "ITM 1sd")):
            for rule, k_sig in VARIANTS:
                label = rule if rule in ("hold", "prem50") else f"{rule} {k_sig}sd"
                s, rc, rp, up = summarize(p, depth, rule, k_sig)
                rows.append(dict(strike=dname, exit=label, **s))
                keep[(dname, label)] = (rc, rp, up)
        t = pd.DataFrame(rows)
        print(t.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
        print("  CAGR / Sharpe / max DD at 5% of equity in premium per day (median of 300 draws):")
        for key in (("ATM", "hold"), ("ATM", "stop 0.5sd"), ("ITM 1sd", "hold"),
                    ("ITM 1sd", "stop 0.5sd"), ("ITM 1sd", "bracket 0.5sd")):  # fmt: skip
            rc, rp, up = keep[key]
            line = f"    {key[0]:9s} {key[1]:13s}"
            for q in (0.55, 0.60, 0.65):
                c, sh, dd = sim(p["t0"], rc, rp, up, q, 0.05)
                line += f" | q={q:.2f}: {c:+.0%} / {sh:.2f} / {dd:.0%}"
            print(line)
