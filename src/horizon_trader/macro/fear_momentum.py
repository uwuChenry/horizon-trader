"""Fear + momentum, long/short SPY timing (pre-registered round 2 of the fear study).

    uv run python -m horizon_trader.macro.fear_momentum [--save]

Rules: research/fear_timing/momentum/protocol.md. Signal at the close of t, trade at the next
open; 5 bps per side; shorts pay -SPY (incl. dividends, adjusted prices) + 0.30%/yr borrow;
cash and short collateral earn T-bills (generous at $5k).
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.macro.fear_timing import COST, load_inputs
from horizon_trader.macro.gold_dollar import newey_west_t

BORROW = 0.003
OUT = Path(__file__).resolve().parents[3] / "research" / "fear_timing" / "momentum"
PERIODS = {
    "price": ("1994-02-01", (("1994", "2009"), ("2010", "2026"))),
    "fg": ("2011-02-01", (("2011", "2018"), ("2019", "2026"))),
}
YEARS = {
    "2000-02": ("2000", "2002"),
    "2008": ("2008", "2008"),
    "2020": ("2020", "2020"),
    "2022": ("2022", "2022"),
    "2025": ("2025", "2025"),
}


# ------------------------------------------------------------------ signals (row t: data <= t)


def month_end_signal(daily_flag: pd.Series) -> pd.Series:
    """Evaluate a flag at each month's last session and hold it through the next month."""
    ends = daily_flag.groupby(daily_flag.index.to_period("M")).tail(1)
    last = ends.index[-1]
    if last < last + pd.offsets.BMonthEnd(0):  # unfinished month: not a month end yet
        ends = ends.iloc[:-1]
    return ends.reindex(daily_flag.index).ffill()


def faber_flag(close: pd.Series) -> pd.Series:
    """Close above the 10-month average of month-end closes (NaN until 10 months exist)."""
    m = close.groupby(close.index.to_period("M")).tail(1)
    sma = m.rolling(10).mean()
    flag = (m > sma).astype(float).where(sma.notna())
    return flag.reindex(close.index)


def tsmom_flag(close: pd.Series, rf: pd.Series) -> pd.Series:
    """12-month return above the 12-month T-bill return."""
    r12 = close / close.shift(252) - 1
    rf12 = np.expm1(np.log1p(rf).rolling(252).sum())
    return (r12 > rf12).astype(float).where(r12.notna())


def updown_state(up: pd.Series, down: pd.Series, down_value: float) -> pd.Series:
    """Long after an `up` day, `down_value` after a `down` day, else keep (start long)."""
    state, out = 1.0, []
    for u, d in zip(up.fillna(False), down.fillna(False), strict=True):
        if d:
            state = down_value
        elif u:
            state = 1.0
        out.append(state)
    return pd.Series(out, index=up.index)


def trend_rebound(above: pd.Series, rebound: pd.Series, down_value: float) -> pd.Series:
    """Long above the trend; below it long only while `rebound`, else `down_value`."""
    return pd.Series(
        np.where(above.fillna(False), 1.0, np.where(rebound.fillna(False), 1.0, down_value)),
        index=above.index,
    )


def build_rules(df: pd.DataFrame) -> dict[str, tuple[pd.Series, str, str | None]]:
    """name -> (position at close t, period key, control name or None)."""
    close, vix = df["close"], df["vix"]
    fg = df["fg"].ffill(limit=5).where(df.index >= df["fg"].first_valid_index())
    rf = df["irx"] / 100 / 252
    above200 = close > close.rolling(200).mean()
    faber = month_end_signal(faber_flag(close))
    tsm = month_end_signal(tsmom_flag(close, rf))
    r = {}
    for short, tag in ((0.0, "LF"), (-1.0, "LS")):
        r[f"L-Faber10m-{tag}"] = (
            faber.where(faber.isna(), faber.replace(0.0, short)),
            "price",
            None,
        )
        r[f"L-TSMOM12m-{tag}"] = (tsm.where(tsm.isna(), tsm.replace(0.0, short)), "price", None)
    for n in (5, 20):
        ret_n, fg_n = close.pct_change(n), fg.diff(n)
        for short, tag in ((-1.0, "LS"), (0.0, "LF")):
            ctrl = f"P{n}-{tag} (control)"
            r[ctrl] = (updown_state(ret_n > 0, ret_n < 0, short), "fg", None)
            r[f"D{n}-{tag}"] = (
                updown_state((ret_n > 0) & (fg_n > 0), (ret_n < 0) & (fg_n < 0), short),
                "fg",
                ctrl,
            )
    fg_rebound = (fg.rolling(20).min() < 25) & (fg.diff(5) > 0)
    vix_rebound = (vix.rolling(20).max() > 30) & (vix.diff(5) < 0)
    for short, tag in ((-1.0, "LS"), (0.0, "LF")):
        for period in ("price", "fg"):
            r[f"S200-{tag} (control, {period})"] = (
                trend_rebound(above200, pd.Series(False, index=df.index), short),
                period,
                None,
            )
        r[f"C-VIX-{tag}"] = (
            trend_rebound(above200, vix_rebound, short),
            "price",
            f"S200-{tag} (control, price)",
        )
        r[f"C-FG-{tag}"] = (
            trend_rebound(above200, fg_rebound, short),
            "fg",
            f"S200-{tag} (control, fg)",
        )
    return r


# ------------------------------------------------------------------ returns and stats


def ls_returns(pos: pd.Series, df: pd.DataFrame, cost=COST, borrow=BORROW) -> pd.DataFrame:
    """Return from open t to open t+1 holding what the close of t-1 decided (+1/0/-1)."""
    oo = df["open"].shift(-1) / df["open"] - 1
    rf = df["irx"] / 100 / 252
    held = pos.shift(1).fillna(0.0)
    turn = held.diff().abs().fillna(held.abs())
    ret = (
        held * oo
        + (1 - held.clip(lower=0)) * rf
        - borrow / 252 * (-held).clip(lower=0)
        - cost * turn
    )
    return pd.DataFrame({"ret": ret, "rf": rf, "held": held, "spy": oo}).dropna()


def stats(r: pd.DataFrame) -> dict:
    eq = (1 + r["ret"]).cumprod()
    years = len(r) / 252
    ex, mx = r["ret"] - r["rf"], r["spy"] - r["rf"]
    beta = ex.cov(mx) / mx.var()
    resid = ex - beta * mx
    return {
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Sharpe": ex.mean() / ex.std() * math.sqrt(252),
        "MaxDD": (eq / eq.cummax() - 1).min(),
        "long%": (r["held"] > 0).mean(),
        "short%": (r["held"] < 0).mean(),
        "trades/yr": (r["held"].diff().abs() > 0).sum() / years,
        "beta": beta,
        "alpha": resid.mean() * 252,
        "alpha_t": newey_west_t(resid, 5),
    }


def period_return(r: pd.DataFrame, a: str, b: str) -> float:
    x = r.loc[a:b, "ret"]
    return (1 + x).prod() - 1 if len(x) else math.nan


def evaluate(df: pd.DataFrame) -> pd.DataFrame:
    rules = build_rules(df)
    rows, sharpe = [], {}
    for key, (start, halves) in PERIODS.items():
        d = df.loc[start:]
        bh = ls_returns(pd.Series(1.0, index=d.index), d)
        bh_halves = [stats(bh.loc[a:b])["Sharpe"] for a, b in halves]
        rows.append(_row(f"SPY buy & hold ({key})", bh, halves, key, None, None))
        for name, (pos, period, _ctrl) in rules.items():
            if period != key:
                continue
            r = ls_returns(pos.loc[d.index], d)
            row = _row(name, r, halves, key, bh_halves, None)
            sharpe[name] = row["Sharpe"]
            rows.append(row)
    out = pd.DataFrame(rows).set_index("rule")
    for name, (_, _, ctrl) in rules.items():
        if "control" in name:
            out.loc[name, "PASS"] = np.nan
            continue
        ok = bool(out.loc[name, "beats_bh_both_halves"])
        if ctrl is not None:
            out.loc[name, "control_Sharpe"] = sharpe[ctrl]
            ok = ok and sharpe[name] > sharpe[ctrl]
        out.loc[name, "PASS"] = ok
    return out


def _row(name, r, halves, key, bh_halves, _) -> dict:
    s = stats(r)
    h = [stats(r.loc[a:b])["Sharpe"] for a, b in halves]
    row = {"rule": name, "period": key, **s, "Sharpe_h1": h[0], "Sharpe_h2": h[1]}
    if bh_halves is not None:
        row["beats_bh_both_halves"] = h[0] > bh_halves[0] and h[1] > bh_halves[1]
    for label, (a, b) in YEARS.items():
        row[label] = period_return(r, a, b)
    return row


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--save", action="store_true", help="write rules.csv to research/")
    args = p.parse_args()
    df = load_inputs()
    out = evaluate(df)
    cols = [
        "CAGR",
        "Sharpe",
        "Sharpe_h1",
        "Sharpe_h2",
        "MaxDD",
        "long%",
        "short%",
        "trades/yr",
        "beta",
        "alpha",
        "alpha_t",
        "control_Sharpe",
        "PASS",
    ]
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(out[cols].to_string(float_format=lambda v: f"{v:,.2f}"))
        print()
        print(out[list(YEARS)].to_string(float_format=lambda v: f"{v * 100:,.1f}%"))
    tests = out["PASS"].dropna()
    print(f"\n{int(tests.sum())} of {len(tests)} pre-registered tests pass")
    if args.save:
        OUT.mkdir(parents=True, exist_ok=True)
        out.to_csv(OUT / "rules.csv", float_format="%.4f")
        print("saved", OUT / "rules.csv")


if __name__ == "__main__":
    main()
