"""Buying fear: is SPY "almost certain" to be up after a VIX spike or extreme CNN Fear & Greed?

    uv run python -m horizon_trader.macro.fear_timing [--save]

Rules fixed before running: research/fear_timing/protocol.md. Signal at the close of day t,
trade at SPY's open on t+1 (VIX settles at 16:15 ET, after SPY's close). Cash earns the
13-week T-bill; 5 bps per side.

F&G history: github.com/whit3rabbit/fear-greed-data `fear-greed.csv`, saved to
data/fear_greed/whit3rabbit_fear-greed.csv (CNN's own endpoint refuses scripts).
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.config import data_dir
from horizon_trader.datasources.store import load_bars

HORIZONS = {"1m": 21, "3m": 63, "6m": 126, "12m": 252}
VIX_LEVELS = (20, 25, 30, 35, 40, 50)
FG_LEVELS = (25, 17, 10)
EPISODE_GAP = 63
COST = 0.0005
OUT = Path(__file__).resolve().parents[3] / "research" / "fear_timing"
FG_FILE = "whit3rabbit_fear-greed.csv"


# ------------------------------------------------------------------ data


def load_fear_greed(path: Path | None = None) -> pd.Series:
    path = path or data_dir() / "fear_greed" / FG_FILE
    df = pd.read_csv(path, parse_dates=["Date"])
    s = df.set_index("Date")["Fear Greed"].astype(float)
    return s[~s.index.duplicated(keep="last")].sort_index()


def load_inputs() -> pd.DataFrame:
    bars = load_bars(["SPY", "^VIX", "^IRX"])
    df = pd.DataFrame(
        {
            "open": bars["open"]["SPY"],
            "close": bars["close"]["SPY"],
            "vix": bars["close"]["^VIX"],
            "irx": bars["close"]["^IRX"],
        }
    ).dropna(subset=["open", "close"])
    df["irx"] = df["irx"].ffill()
    # F&G aligned to SPY sessions; later rows (today's unfinished value) fall away.
    df["fg"] = load_fear_greed().reindex(df.index)
    return df


# ------------------------------------------------------------------ signals (row t: data <= t)


def episode_starts(cond: pd.Series, gap: int = EPISODE_GAP) -> pd.Series:
    """First True after at least `gap` rows without one."""
    c = cond.fillna(False).astype(bool)
    prior = c.shift(1, fill_value=False).astype(int).rolling(gap, min_periods=1).max()
    return c & (prior == 0)


def hold_signal(trigger: pd.Series, days: int) -> pd.Series:
    """1 for `days` rows starting at any trigger (a new trigger restarts the clock)."""
    return trigger.fillna(False).astype(int).rolling(days, min_periods=1).max().astype(float)


def band_signal(enter: pd.Series, exit_: pd.Series) -> pd.Series:
    """Long from an `enter` close until an `exit_` close (exit wins ties)."""
    state, out = 0.0, []
    for e, x in zip(enter.fillna(False), exit_.fillna(False), strict=True):
        if state and x:
            state = 0.0
        elif not state and e and not x:
            state = 1.0
        out.append(state)
    return pd.Series(out, index=enter.index)


# ------------------------------------------------------------------ returns


def forward_return(opens: pd.Series, h: int) -> pd.Series:
    """Open t+1 to open t+1+h (signal known at the close of t)."""
    return opens.shift(-1 - h) / opens.shift(-1) - 1


def strategy_returns(signal: pd.Series, df: pd.DataFrame, cost: float = COST) -> pd.DataFrame:
    """Daily rows: return from open t to open t+1, holding what the close of t-1 decided."""
    oo = df["open"].shift(-1) / df["open"] - 1
    rf = df["irx"] / 100 / 252
    held = signal.shift(1).fillna(0.0)
    turn = held.diff().abs().fillna(held.abs())
    ret = held * oo + (1 - held) * rf - cost * turn
    return pd.DataFrame({"ret": ret, "rf": rf, "held": held, "spy": oo}).dropna()


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (mid - half, mid + half)


def metrics(r: pd.DataFrame) -> dict:
    if r.empty:
        return {}
    eq = (1 + r["ret"]).cumprod()
    years = len(r) / 252
    ex = r["ret"] - r["rf"]
    held = r["held"]
    seg = (held != held.shift()).cumsum()[held > 0]
    trips = (1 + r.loc[seg.index, "ret"]).groupby(seg).prod() - 1
    return {
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Sharpe": ex.mean() / ex.std() * np.sqrt(252) if ex.std() > 0 else math.nan,
        "MaxDD": (eq / eq.cummax() - 1).min(),
        "exposure": held.mean(),
        "trips": len(trips),
        "win_trips": (trips > 0).mean() if len(trips) else math.nan,
    }


def matched_mix(r: pd.DataFrame, exposure: float) -> pd.DataFrame:
    m = r.copy()
    m["ret"] = exposure * r["spy"] + (1 - exposure) * r["rf"]
    m["held"] = exposure
    return m


# ------------------------------------------------------------------ reports


def event_table(cond: pd.Series, df: pd.DataFrame, gap: int = EPISODE_GAP) -> pd.DataFrame:
    rows = []
    starts = episode_starts(cond, gap)
    for name, h in HORIZONS.items():
        f = forward_return(df["open"], h)
        for label, mask in (("all days", pd.Series(True, index=df.index)), ("signal days", cond)):
            x = f[mask.fillna(False) & f.notna() & cond.reindex(f.index).notna()]
            rows.append(_dist_row(name, label, x))
        e = f[starts & f.notna()]
        row = _dist_row(name, "episodes", e)
        lo, hi = wilson(int((e > 0).sum()), len(e))
        row.update(ci_lo=lo, ci_hi=hi)
        rows.append(row)
    return pd.DataFrame(rows)


def _dist_row(h: str, label: str, x: pd.Series) -> dict:
    return {
        "h": h,
        "sample": label,
        "N": len(x),
        "up%": (x > 0).mean() * 100 if len(x) else math.nan,
        "mean%": x.mean() * 100,
        "median%": x.median() * 100,
        "p5%": x.quantile(0.05) * 100 if len(x) else math.nan,
        "worst%": x.min() * 100 if len(x) else math.nan,
    }


def episode_list(cond: pd.Series, df: pd.DataFrame, col: str) -> pd.DataFrame:
    starts = episode_starts(cond)
    out = pd.DataFrame(index=df.index[starts])
    out[col] = df.loc[starts, col]
    for name, h in HORIZONS.items():
        out[name + "%"] = forward_return(df["open"], h)[starts] * 100
    fwd = df["close"].shift(-1)
    path_low = [
        (df["close"].iloc[i + 1 : i + 253].min() / fwd.iloc[i] - 1) * 100
        for i in np.flatnonzero(starts.to_numpy())
    ]
    out["low_12m%"] = path_low
    return out


def rules(df: pd.DataFrame) -> dict[str, tuple[pd.Series, str]]:
    vix, fg = df["vix"], df["fg"]
    out = {}
    for x in (25, 30, 40):
        for h in (126, 252):
            out[f"VIX>{x} hold {h}d"] = (hold_signal(vix > x, h), "vix")
    for x, y in ((25, 15), (30, 20), (40, 25)):
        out[f"VIX>{x} until <{y}"] = (band_signal(vix > x, vix < y), "vix")
    for e in FG_LEVELS:
        for g in (55, 75):
            out[f"F&G<{e} until >{g}"] = (band_signal(fg < e, fg > g), "fg")
    return out


HALVES = {
    "vix": (("1993", "2009"), ("2010", "2026")),
    "fg": (("2011", "2018"), ("2019", "2026")),
}


def rule_table(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    starts = {"vix": df["vix"].first_valid_index(), "fg": df["fg"].first_valid_index()}
    bench_done = set()
    for name, (sig, src) in rules(df).items():
        d = df.loc[starts[src] :]
        r = strategy_returns(sig.loc[d.index], d)
        if src not in bench_done:
            bh = strategy_returns(pd.Series(1.0, index=d.index), d)
            rows.append(_rule_row(f"SPY buy & hold ({src} period)", bh, None, HALVES[src]))
            bench_done.add(src)
        else:
            bh = strategy_returns(pd.Series(1.0, index=d.index), d)
        m = metrics(r)
        mix = metrics(matched_mix(r, m["exposure"]))
        row = _rule_row(name, r, mix, HALVES[src])
        b1, b2 = (metrics(_slice(bh, h)) for h in HALVES[src])
        row["PASS"] = (
            row["Sharpe_h1"] > b1["Sharpe"]
            and row["Sharpe_h2"] > b2["Sharpe"]
            and m["CAGR"] > mix["CAGR"]
        )
        rows.append(row)
    return pd.DataFrame(rows).set_index("rule")


def _slice(r: pd.DataFrame, half: tuple[str, str]) -> pd.DataFrame:
    return r.loc[half[0] : half[1]]


def _rule_row(name, r, mix, halves) -> dict:
    m = metrics(r)
    h1, h2 = (metrics(_slice(r, h)) for h in halves)
    row = {"rule": name, **m, "Sharpe_h1": h1["Sharpe"], "Sharpe_h2": h2["Sharpe"]}
    row["mix_CAGR"] = mix["CAGR"] if mix else math.nan
    return row


def _fmt(df: pd.DataFrame) -> str:
    return df.to_string(float_format=lambda v: f"{v:,.2f}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--save", action="store_true", help="write CSV evidence to research/")
    args = p.parse_args()

    df = load_inputs()
    print(
        f"SPY {df.index[0].date()} to {df.index[-1].date()}; F&G from "
        f"{df['fg'].first_valid_index().date()}; last VIX {df['vix'].iloc[-1]:.1f}, "
        f"F&G {df['fg'].iloc[-1]:.1f}\n"
    )

    tables = {}
    for x in VIX_LEVELS:
        t = event_table(df["vix"] > x, df)
        tables[f"vix_gt_{x}"] = t
        print(f"== VIX close > {x} ==")
        print(_fmt(t.set_index(["h", "sample"])), "\n")
    fg = df.loc[df["fg"].first_valid_index() :]
    for e in FG_LEVELS:
        t = event_table(fg["fg"] < e, fg)
        tables[f"fg_lt_{e}"] = t
        print(f"== F&G close < {e} (2011+) ==")
        print(_fmt(t.set_index(["h", "sample"])), "\n")

    eps = {}
    for x in (30, 40):
        eps[f"episodes_vix_gt_{x}"] = episode_list(df["vix"] > x, df, "vix")
        print(f"== Episodes: first VIX close > {x} after {EPISODE_GAP}+ days ==")
        print(_fmt(eps[f"episodes_vix_gt_{x}"]), "\n")
    for e in (25, 17):
        eps[f"episodes_fg_lt_{e}"] = episode_list(fg["fg"] < e, fg, "fg")
        print(f"== Episodes: first F&G close < {e} after {EPISODE_GAP}+ days ==")
        print(_fmt(eps[f"episodes_fg_lt_{e}"]), "\n")

    rt = rule_table(df)
    print("== Trading rules (5 bps/side, cash at T-bills; mix = SPY at the same exposure) ==")
    print(_fmt(rt))

    if args.save:
        OUT.mkdir(parents=True, exist_ok=True)
        pd.concat(tables, names=["condition"]).to_csv(OUT / "event_study.csv", float_format="%.3f")
        pd.concat(eps, names=["set"]).to_csv(OUT / "episodes.csv", float_format="%.2f")
        rt.to_csv(OUT / "rules.csv", float_format="%.4f")
        print("\nsaved CSVs to", OUT)


if __name__ == "__main__":
    main()
