"""Rebound signals, QQQ, and sizing instead of switching (round 4 of the timing studies).

    uv run python -m horizon_trader.macro.rebound [--save]

Rules: research/fear_timing/rebounds/protocol.md. Part A: what do index rebounds look like
(event study + Goulding-Harvey-Mazzoleni market states). Part B: long-only sizing rules
(60-day, 12-month, vol-managed, fast/slow blend and combinations). Signal at the close of t,
traded at the close of t+1, 5 bps per unit of weight, cash at T-bills.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.macro.fear_momentum import month_end_signal
from horizon_trader.macro.trend_lookback import drawdowns

COST = 0.0005
TARGET_VOL = 0.15
OUT = Path(__file__).resolve().parents[3] / "research" / "fear_timing" / "rebounds"
MARKETS = {  # name: (ticker, first date, drawdown depth for episodes)
    "Nasdaq-100": ("^NDX", "1985-10-01", -0.20),
    "QQQ": ("QQQ", None, -0.20),
    "S&P 500": ("^GSPC", "1950-01-01", -0.15),
    "SPY": ("SPY", None, -0.15),
}
NDX_HALVES = (("1986", "2005"), ("2006", "2026"))


def load_all() -> dict[str, pd.DataFrame]:
    tickers = [t for t, _, _ in MARKETS.values()]
    bars = load_bars([*tickers, "^VIX", "^IRX"])
    irx = bars["close"]["^IRX"]
    vix = bars["close"]["^VIX"]
    out = {}
    for name, (t, start, _) in MARKETS.items():
        close = bars["close"][t].dropna()
        if start:
            close = close.loc[start:]
        # ^IRX starts in 1960: the 1950s get its first value (protocol note)
        rf = irx.reindex(close.index).ffill().bfill()
        out[name] = pd.DataFrame({"close": close, "irx": rf, "vix": vix.reindex(close.index)})
    return out


# ------------------------------------------------------------------ weights (row t: data <= t)


def realized_vol(close: pd.Series, n: int = 21) -> pd.Series:
    return close.pct_change().rolling(n).std() * math.sqrt(252)


def weights(close: pd.Series) -> dict[str, pd.Series]:
    r12 = close / close.shift(252) - 1
    r1 = close / close.shift(21) - 1
    r60 = close / close.shift(60) - 1
    var = close.pct_change().rolling(21).var() * 252
    vol_w = month_end_signal((TARGET_VOL**2 / var).clip(upper=1.0))
    in60 = (r60 > 0).astype(float).where(r60.notna())
    tsm = month_end_signal((r12 > 0).astype(float).where(r12.notna()))
    blend = month_end_signal((0.5 * (r12 > 0) + 0.5 * (r1 > 0)).astype(float).where(r12.notna()))
    return {
        "B0 buy & hold": pd.Series(1.0, index=close.index),
        "B1 60-day in/out": in60,
        "B2 12-month in/out": tsm,
        "B3 vol-managed": vol_w,
        "B4 fast/slow blend": blend,
        "B5 blend x vol": blend * vol_w,
        "B6 60-day x vol": in60 * vol_w,
    }


# ------------------------------------------------------------------ returns


def returns(w: pd.Series, df: pd.DataFrame, cost: float = COST) -> pd.DataFrame:
    """Day t's return holding the weight decided at close t-2 and traded at close t-1."""
    r = df["close"].pct_change()
    rf = df["irx"].shift(1) / 100 / 252
    held = w.shift(2)
    turn = held.diff().abs()
    ret = held * r + (1 - held) * rf - cost * turn.fillna(0)
    return pd.DataFrame({"ret": ret, "rf": rf, "held": held, "mkt": r}).dropna()


def stats(r: pd.DataFrame) -> dict:
    eq = (1 + r["ret"]).cumprod()
    ex = r["ret"] - r["rf"]
    years = len(r) / 252
    return {
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Sharpe": ex.mean() / ex.std() * math.sqrt(252),
        "MaxDD": (eq / eq.cummax() - 1).min(),
        "exposure": r["held"].mean(),
        "turnover/yr": r["held"].diff().abs().sum() / years,
    }


def capture(r: pd.DataFrame, close: pd.Series, depth: float) -> pd.DataFrame:
    """Per finished drawdown: share of the fall avoided and of the rebound captured."""
    rows = []
    for ep in drawdowns(close.loc[r.index[0] :], depth).itertuples():
        if pd.isna(ep.recovered):
            continue
        fall = r.loc[ep.peak : ep.trough].iloc[1:]
        rise = r.loc[ep.trough : ep.recovered].iloc[1:]
        mkt_fall = (1 + fall["mkt"]).prod() - 1
        s_fall = (1 + fall["ret"]).prod() - 1
        mkt_rise = (1 + rise["mkt"]).prod() - 1
        s_rise = (1 + rise["ret"]).prod() - 1
        rows.append(
            {
                "peak": ep.peak.date(),
                "trough": ep.trough.date(),
                "recovered": ep.recovered.date(),
                "index_fall": mkt_fall,
                "rule_fall": s_fall,
                "fall_avoided": 1 - s_fall / mkt_fall,
                "index_rebound": mkt_rise,
                "rule_rebound": s_rise,
                "rebound_captured": math.log1p(s_rise) / math.log1p(mkt_rise),
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ part A: rebound signals


def episode_signals(df: pd.DataFrame, depth: float, use_vix: bool) -> pd.DataFrame:
    close = df["close"]
    vol20 = realized_vol(close, 20)
    sma50 = close.rolling(50).mean()
    rows = []
    for ep in drawdowns(close, depth).itertuples():
        ongoing = pd.isna(ep.recovered)
        end = close.index[-1] if ongoing else ep.recovered
        seg = close.loc[ep.peak : end]
        dd = seg / seg.iloc[0] - 1
        armed = dd.index[dd <= -0.10]
        if not len(armed):
            continue
        conds = {
            "A0 60-day return > 0": (seg / close.shift(60).loc[seg.index] - 1) > 0,
            "A1 20-day return > 0": (seg / close.shift(20).loc[seg.index] - 1) > 0,
            "A2 10% off the low": seg >= 1.10 * seg.cummin(),
            "A3 vol down a third": vol20.loc[seg.index] <= (2 / 3) * vol20.loc[seg.index].cummax(),
            "A4 above 50-day avg": seg > sma50.loc[seg.index],
        }
        if use_vix and ep.peak >= pd.Timestamp("1990-01-02"):
            v = df["vix"].loc[seg.index]
            conds["A5 VIX 25% off its high"] = v <= 0.75 * v.cummax()
        trough_px = seg.min()
        for name, c in conds.items():
            c = c.fillna(False).astype(bool)
            fire = c & ~c.shift(1, fill_value=True)
            fire = fire[fire.index >= armed[0]]
            dates = fire.index[fire]
            row = {
                "peak": ep.peak.date(),
                "signal": name,
                "ongoing": ongoing,
                "depth": ep.depth,
                "firings": len(dates),
            }
            if len(dates):
                f = dates[0]
                px = seg.loc[f]
                row.update(
                    first_fire=f.date(),
                    dd_at_fire=px / seg.iloc[0] - 1,
                    after_bottom=(not ongoing) and f >= ep.trough,
                    further_fall=seg.loc[f:].min() / px - 1,
                    rebound_captured=(
                        math.log(seg.iloc[-1] / px) / math.log(seg.iloc[-1] / trough_px)
                        if not ongoing
                        else np.nan
                    ),
                )
            rows.append(row)
    return pd.DataFrame(rows)


def signal_summary(ev: pd.DataFrame) -> pd.DataFrame:
    done = ev[~ev["ongoing"] & ev["first_fire"].notna()]
    g = done.groupby("signal")
    return pd.DataFrame(
        {
            "episodes": g.size(),
            "after_bottom%": g["after_bottom"].mean() * 100,
            "median_further_fall%": g["further_fall"].median() * 100,
            "worst_further_fall%": g["further_fall"].min() * 100,
            "median_rebound_captured%": g["rebound_captured"].median() * 100,
            "median_firings": g["firings"].median(),
        }
    )


def state_table(close: pd.Series) -> pd.DataFrame:
    m = close.groupby(close.index.to_period("M")).last()
    r12, r1 = m / m.shift(12) - 1, m / m.shift(1) - 1
    nxt = r1.shift(-1)
    state = np.select(
        [(r12 > 0) & (r1 > 0), (r12 > 0) & (r1 <= 0), (r12 <= 0) & (r1 <= 0)],
        ["bull", "correction", "bear"],
        "rebound",
    )
    d = pd.DataFrame({"state": state, "next": nxt}).dropna()
    d = d[r12.reindex(d.index).notna()]
    g = d.groupby("state")["next"]
    out = pd.DataFrame(
        {
            "months%": g.size() / len(d) * 100,
            "next_mean%": g.mean() * 100,
            "next_vol%": g.std() * 100,
            "next_up%": g.apply(lambda x: (x > 0).mean() * 100),
        }
    )
    out["mean/vol"] = out["next_mean%"] / out["next_vol%"]
    return out.loc[["bull", "correction", "bear", "rebound"]]


# ------------------------------------------------------------------ main


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--save", action="store_true", help="write CSVs to research/")
    args = p.parse_args()
    data = load_all()
    fmt = {"float_format": lambda v: f"{v:,.2f}"}
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)

    events, summaries, states = {}, {}, {}
    for name in ("S&P 500", "Nasdaq-100"):
        df = data[name]
        ev = episode_signals(df, MARKETS[name][2], use_vix=name == "S&P 500")
        events[name], summaries[name] = ev, signal_summary(ev)
        states[name] = state_table(df["close"])
        print(
            f"== Part A, {name}: first firing of each rebound signal per drawdown "
            f"(<= {MARKETS[name][2]:.0%}) =="
        )
        print(summaries[name].to_string(**fmt), "\n")
        print(f"== Market states, {name} (signs of 12-month and 1-month return) ==")
        print(states[name].to_string(**fmt), "\n")
    print("== First firings per episode, Nasdaq-100 ==")
    show = events["Nasdaq-100"].pivot_table(
        index="peak", columns="signal", values="further_fall", aggfunc="first"
    )
    print((show * 100).to_string(float_format=lambda v: f"{v:,.0f}%"), "\n")

    rows, caps = [], {}
    for name, df in data.items():
        w = weights(df["close"])
        start = max(s.first_valid_index() for s in w.values())
        d = df.loc[start:]
        res = {k: returns(v.loc[d.index], d) for k, v in w.items()}
        bh = stats(res["B0 buy & hold"])
        bh_h = [stats(res["B0 buy & hold"].loc[a:b])["Sharpe"] for a, b in NDX_HALVES]
        for k, r in res.items():
            row = {"market": name, "rule": k, "from": r.index[0].date(), **stats(r)}
            row["beats_bh"] = row["Sharpe"] > bh["Sharpe"]
            if name == "Nasdaq-100":
                h = [stats(r.loc[a:b])["Sharpe"] for a, b in NDX_HALVES]
                row.update(Sharpe_h1=h[0], Sharpe_h2=h[1])
                row["beats_bh_halves"] = h[0] > bh_h[0] and h[1] > bh_h[1]
                caps[k] = capture(r, df["close"], MARKETS[name][2])
            rows.append(row)
    table = pd.DataFrame(rows)
    passes = {}
    for k in table["rule"].unique():
        if k.startswith("B0"):
            continue
        t = table[table["rule"] == k].set_index("market")
        passes[k] = bool(t.loc["Nasdaq-100", "beats_bh_halves"]) and all(
            bool(t.loc[m, "beats_bh"]) for m in ("QQQ", "S&P 500", "SPY")
        )
    table["PASS"] = table["rule"].map(passes)
    print("== Part B: sizing rules ==")
    print(table.set_index(["market", "rule"]).to_string(**fmt), "\n")

    cap_sum = pd.DataFrame(
        {
            k: {
                "median_fall_avoided%": c["fall_avoided"].median() * 100,
                "median_rebound_captured%": c["rebound_captured"].median() * 100,
                "episodes": len(c),
            }
            for k, c in caps.items()
        }
    ).T
    print("== Nasdaq-100 drawdowns <= -20%: fall avoided vs rebound captured ==")
    print(cap_sum.to_string(**fmt), "\n")
    for k in ("B1 60-day in/out", "B3 vol-managed", "B5 blend x vol"):
        print(f"-- {k} --")
        print(caps[k].to_string(index=False, **fmt), "\n")
    print(f"{sum(passes.values())} of {len(passes)} rules pass")

    if args.save:
        OUT.mkdir(parents=True, exist_ok=True)
        pd.concat(events, names=["market"]).to_csv(OUT / "signal_events.csv", float_format="%.4f")
        pd.concat(summaries, names=["market"]).to_csv(
            OUT / "signal_summary.csv", float_format="%.3f"
        )
        pd.concat(states, names=["market"]).to_csv(OUT / "states.csv", float_format="%.3f")
        table.to_csv(OUT / "sizing.csv", index=False, float_format="%.4f")
        pd.concat(caps, names=["rule"]).to_csv(OUT / "capture.csv", float_format="%.4f")
        print("saved CSVs to", OUT)


if __name__ == "__main__":
    main()
