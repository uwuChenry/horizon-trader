"""60-day trend filter on SPY (and QQQ), long or cash: does it dodge the fast selloffs?

    uv run python -m horizon_trader.macro.trend_lookback [--save]

Rules: research/fear_timing/lookback60/protocol.md. Signal at the close of t, trade at the
next open, 5 bps per side, cash at T-bills (the engine from macro.fear_timing).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.macro.fear_momentum import YEARS, ls_returns, period_return
from horizon_trader.macro.fear_timing import matched_mix, metrics, strategy_returns

LOOKBACK = 60
CURVE = (20, 40, 60, 90, 120, 200, 252)
HALVES = (("1993", "2009"), ("2010", "2026"))
OUT = Path(__file__).resolve().parents[3] / "research" / "fear_timing" / "lookback60"


def load(ticker: str) -> pd.DataFrame:
    bars = load_bars([ticker, "^IRX"])
    df = pd.DataFrame(
        {"open": bars["open"][ticker], "close": bars["close"][ticker], "irx": bars["close"]["^IRX"]}
    ).dropna(subset=["open", "close"])
    df["irx"] = df["irx"].ffill()
    return df


# ------------------------------------------------------------------ signals (row t: data <= t)


def ret_signal(close: pd.Series, n: int) -> pd.Series:
    """1 if the close is above the close n sessions earlier (NaN until n sessions exist)."""
    past = close.shift(n)
    return (close > past).astype(float).where(past.notna())


def sma_signal(close: pd.Series, n: int) -> pd.Series:
    sma = close.rolling(n).mean()
    return (close > sma).astype(float).where(sma.notna())


# ------------------------------------------------------------------ evaluation


def run(df: pd.DataFrame, signal: pd.Series, start) -> pd.DataFrame:
    d = df.loc[start:]
    return strategy_returns(signal.loc[d.index], d)


def summary(name: str, r: pd.DataFrame, bh: pd.DataFrame | None) -> dict:
    m = metrics(r)
    h = [metrics(r.loc[a:b]) for a, b in HALVES]
    row = {"rule": name, **m}
    row.update(
        Sharpe_h1=h[0]["Sharpe"], Sharpe_h2=h[1]["Sharpe"], DD_h1=h[0]["MaxDD"], DD_h2=h[1]["MaxDD"]
    )
    if bh is not None:
        b = metrics(bh)
        bh_h = [metrics(bh.loc[a:x]) for a, x in HALVES]
        mix = metrics(matched_mix(r, m["exposure"]))
        row["mix_CAGR"] = mix["CAGR"]
        row["PASS_return"] = (
            h[0]["Sharpe"] > bh_h[0]["Sharpe"]
            and h[1]["Sharpe"] > bh_h[1]["Sharpe"]
            and m["CAGR"] > mix["CAGR"]
        )
        row["PASS_drawdown"] = (
            h[0]["MaxDD"] >= 0.6 * bh_h[0]["MaxDD"]
            and h[1]["MaxDD"] >= 0.6 * bh_h[1]["MaxDD"]
            and m["CAGR"] >= b["CAGR"] - 0.02
        )
    return row


def extreme_days(r: pd.DataFrame) -> dict:
    """How many of SPY's worst/best open-to-open days the rule sat out."""
    spy, out = r["spy"], r["held"] == 0
    q_lo, q_hi = spy.quantile(0.01), spy.quantile(0.99)
    return {
        "out_of_worst20": int(out[spy.nsmallest(20).index].sum()),
        "out_of_best20": int(out[spy.nlargest(20).index].sum()),
        "out_of_worst1%": out[spy <= q_lo].mean(),
        "out_of_best1%": out[spy >= q_hi].mean(),
        "time_out": out.mean(),
    }


def drawdowns(close: pd.Series, depth: float = -0.15) -> pd.DataFrame:
    """Peak-to-recovery episodes on closes with a trough at or below `depth`."""
    peak = close.cummax()
    dd = close / peak - 1
    rows, start = [], None
    for t, v in dd.items():
        if v < 0 and start is None:
            start = t
        elif v == 0 and start is not None:
            rows.append((start, t))
            start = None
    if start is not None:
        rows.append((start, None))
    out = []
    for s, e in rows:
        seg = dd.loc[s:e]
        if seg.min() <= depth:
            pk = close.index[close.index.get_loc(s) - 1]
            out.append({"peak": pk, "trough": seg.idxmin(), "recovered": e, "depth": seg.min()})
    return pd.DataFrame(out)


def episode_table(df: pd.DataFrame, r: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for ep in drawdowns(df["close"]).itertuples():
        ongoing = pd.isna(ep.recovered)
        end = r.index[-1] if ongoing else ep.recovered
        window = r.loc[ep.peak : ep.trough]
        held = window["held"]
        exits = held.index[(held == 0) & (held.shift(1, fill_value=1) == 1)]
        first_exit_dd = (
            df.loc[exits[0], "open"] / df.loc[ep.peak, "close"] - 1 if len(exits) else float("nan")
        )
        full = r.loc[ep.peak : end]
        rows.append(
            {
                "peak": ep.peak.date(),
                "trough": ep.trough.date(),
                "recovered": "ongoing" if ongoing else ep.recovered.date(),
                "SPY_depth": ep.depth,
                "SPY_down_at_first_exit": first_exit_dd,
                "rule_peak_to_trough": (1 + window["ret"]).prod() - 1,
                "SPY_peak_to_recovery": (1 + full["spy"]).prod() - 1,
                "rule_peak_to_recovery": (1 + full["ret"]).prod() - 1,
                "switches": int((full["held"].diff().abs() > 0).sum()),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--save", action="store_true", help="write CSVs to research/")
    args = p.parse_args()

    rows, days, eps, curve, years, starts = [], {}, {}, [], {}, {}

    def key_years(r: pd.DataFrame) -> dict:
        return {k: period_return(r, a, b) for k, (a, b) in YEARS.items()}

    for ticker in ("SPY", "QQQ"):
        df = load(ticker)
        start = starts[ticker] = df.index[max(CURVE) + 1]
        bh = run(df, pd.Series(1.0, index=df.index), start)
        rows.append(summary(f"{ticker} buy & hold", bh, None))
        years[f"{ticker} buy & hold"] = key_years(bh)
        for name, sig in (
            (f"{ticker} R1 60d return", ret_signal(df["close"], LOOKBACK)),
            (f"{ticker} R2 60d average", sma_signal(df["close"], LOOKBACK)),
        ):
            r = run(df, sig, start)
            rows.append(summary(name, r, bh))
            days[name] = extreme_days(r)
            years[name] = key_years(r)
            # addendum: short instead of cash
            d = df.loc[start:]
            short = sig.where(sig.isna(), sig.replace(0.0, -1.0))
            r_ls = ls_returns(short.loc[d.index], d)
            rows.append(summary(name + " long/short", r_ls, bh))
            years[name + " long/short"] = key_years(r_ls)
            if ticker == "SPY":
                eps[name] = episode_table(df, r)
        if ticker == "SPY":
            days["SPY buy & hold"] = extreme_days(bh)
            for n in CURVE:
                r = run(df, ret_signal(df["close"], n), start)
                curve.append(summary(f"SPY {n}d return", r, bh))

    fmt = {"float_format": lambda v: f"{v:,.3f}"}
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print("evaluation from", {t: str(s.date()) for t, s in starts.items()}, "\n")
        print(pd.DataFrame(rows).set_index("rule").to_string(**fmt), "\n")
        print("== Lookback curve (R1, SPY) ==")
        print(pd.DataFrame(curve).set_index("rule").to_string(**fmt), "\n")
        print("== Returns in key years ==")
        print(pd.DataFrame(years).T.to_string(float_format=lambda v: f"{v * 100:,.1f}%"), "\n")
        print("== Extreme days sat out ==")
        print(pd.DataFrame(days).T.to_string(**fmt), "\n")
        for name, t in eps.items():
            print(f"== SPY drawdowns >= 15%: {name} ==")
            print(t.to_string(index=False, **fmt), "\n")

    if args.save:
        OUT.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(OUT / "rules.csv", index=False, float_format="%.4f")
        pd.DataFrame(curve).to_csv(OUT / "lookback_curve.csv", index=False, float_format="%.4f")
        pd.DataFrame(days).T.to_csv(OUT / "extreme_days.csv", float_format="%.4f")
        pd.DataFrame(years).T.to_csv(OUT / "key_years.csv", float_format="%.4f")
        pd.concat(eps, names=["rule"]).to_csv(OUT / "drawdowns.csv", float_format="%.4f")
        print("saved CSVs to", OUT)


if __name__ == "__main__":
    main()
