"""Everything on one footing: 0/1/2DTE SPY/QQQ options vs 1x shares vs 3x ETFs (SPXL/TQQQ).

Windows (Massive minute bars, Nov 2021 onward):
  0DTE  9:35 -> 15:50 the same day   (options expire that day; zero_dte.py's model)
  1DTE  15:35 -> next close           (itm_stops.py's model)
  2DTE  15:35 -> close two sessions later (same model; one trade every other day, no overlap)
Options: OTM 0.5 sd, ATM, ITM 0.5 sd, ITM 1 sd (sd = to expiry), held to the window's end or
stopped 0.5 daily sigma against. One contract per trade, P&L at today's contract size
(SPY $720, QQQ $650). Shares / 3x ETF: $5,000 long or short per trade, 3 bp round trip
(1.5 bp for SPY/QQQ), short borrow 2%/yr on the 3x ETFs (0.3% on SPY/QQQ) per calendar night.
A window whose 3x ETF return is more than 5 points off 3x the underlying's is a split and is
dropped.

The forecaster is right about the underlying's direction over the window with probability q,
independent of the size of the move. Stats are exact for that mixture (no simulation):
breakeven q, expected $/yr, and Sharpe (mean / sd of trade P&L, annualized by trades a year).
Pricing (option cells are the range over these): "1d" (VIX/VXN x the VIX1D/VIX ratio), "raw"
(VIX/VXN), for 0DTE also "intraday" (overnight variance removed), all with extrinsic scaled to
each ticker's own snapshot quotes; and "vrp15", the no-free-lunch case: ATM implied vol = 1.15 x
the realized vol of that window in that calendar year (a typical index variance risk premium;
the year's realized vol sets only the price level, never a signal), skew shape from the quotes.
Run from the repo root: uv run python research/short_dte_spreads/compare_all.py
"""

from __future__ import annotations

import math
from pathlib import Path

import itm_stops as m
import numpy as np
import pandas as pd
import zero_dte as zd

from horizon_trader.intraday.market_momentum import load_bars

HERE = Path(__file__).resolve().parent
PRICE = {"SPY": 720.0, "QQQ": 650.0}
LEV = {"SPY": "SPXL", "QQQ": "TQQQ"}
QS = (0.55, 0.60, 0.65)
DEPTHS = ((-0.5, "OTM 0.5sd"), (0.0, "ATM"), (0.5, "ITM 0.5sd"), (1.0, "ITM 1sd"))
EXITS = ((None, "hold"), (0.5, "stop 0.5sd"))
NOTIONAL = 5000.0
COST = {"1x": 1.5e-4, "3x": 3e-4}
BORROW = {"1x": 0.003 / 360, "3x": 0.02 / 360}
WINDOWS = {"0DTE": (0, 252), "1DTE": (1, 252), "2DTE": (2, 126)}  # horizon, trades a year


def stats(d_right: np.ndarray, d_wrong: np.ndarray, per_year: float) -> dict:
    """Exact stats of trade P&L when the call is right with probability q."""
    mr, mw = d_right.mean(), d_wrong.mean()
    out = {"breakeven": -mw / (mr - mw)}
    for q in QS:
        mean = q * mr + (1 - q) * mw
        sd = math.sqrt(max(q * np.mean(d_right**2) + (1 - q) * np.mean(d_wrong**2) - mean**2, 0))
        out[f"$/yr {q:.0%}"] = mean * per_year
        out[f"Sharpe {q:.0%}"] = mean / sd * math.sqrt(per_year)
    return out


VRP = 1.15


def vrp_iv(p: dict, h: int) -> np.ndarray:
    """VRP x the window's realized vol in each calendar year, mapped to every entry."""
    lr = np.log(p["s1"] / p["s0"])
    t_window = (zd.EXIT_J - zd.ENTRY_J) / 390 / 252 if h == 0 else p["rem"][0] / 252
    years = pd.Index(p["t0"].year)
    rv = pd.Series(lr**2).groupby(years).mean().pow(0.5) / math.sqrt(t_window)
    return VRP * rv.reindex(years).to_numpy()


def option_dollars(tk: str, window: str, vrp: bool = False):
    """{(depth, exit): (d_right, d_wrong)} in dollars per contract."""
    h, _ = WINDOWS[window]
    p = zd.paths_0dte(tk) if h == 0 else m.paths(tk, h)
    if vrp:
        p["iv"] = vrp_iv(p, h)
    up = p["s1"] > p["s0"]
    out = {}
    for depth, dname in DEPTHS:
        for k_sig, ename in EXITS:
            pnl = {}
            for right in ("C", "P"):
                if h == 0:
                    r, _, cost = zd.trade_0dte(p, right, depth, k_sig)
                else:
                    rule = "hold" if k_sig is None else "stop"
                    r, _, cost = m.trade_r(p, right, depth, rule, k_sig or 0.0)
                pnl[right] = r * cost / p["s0"] * PRICE[tk] * 100
            out[(dname, ename)] = (
                np.where(up, pnl["C"], pnl["P"]),
                np.where(up, pnl["P"], pnl["C"]),
            )
    return out


def window_returns(ticker: str, window: str) -> pd.DataFrame:
    """Entry/exit prices of one ticker over a window, indexed by entry date."""
    minute, daily = load_bars(ticker)
    w = m.wide(minute)
    dclose = daily.drop_duplicates("date", keep="last").set_index("date")["close"]
    full = w["close"].index[(w["close"].notna().sum(axis=1) == 390).to_numpy()]
    if window == "0DTE":
        s0 = w["open"].loc[full, zd.ENTRY_J]
        return pd.DataFrame({"s0": s0, "s1": w["open"].loc[full, zd.EXIT_J], "nights": 0})
    h = WINDOWS[window][0]
    rows = {}
    for i in range(len(full) - h):
        run = full[i : i + h + 1]
        if (np.diff(run.values).astype("timedelta64[D]").astype(int) <= 4).all():
            rows[run[0]] = (w["open"].loc[run[0], m.ENTRY_J], dclose.get(run[-1], np.nan),
                            (run[-1] - run[0]).days)  # fmt: skip
    return pd.DataFrame.from_dict(rows, orient="index", columns=["s0", "s1", "nights"])


def share_dollars(tk: str, window: str) -> dict:
    """{"1x <tk>": ..., "3x <ETF>": ...} -> (d_right, d_wrong) for $5k long/short."""
    und = window_returns(tk, window)
    etf = window_returns(LEV[tk], window)
    j = und.join(etf, rsuffix="_e", how="inner").dropna()
    r_und = j.s1 / j.s0 - 1
    r_etf = j.s1_e / j.s0_e - 1
    j = j[(r_etf - 3 * r_und).abs() < 0.05]  # drop split days in the unadjusted files
    r_und, r_etf = r_und.loc[j.index], r_etf.loc[j.index]
    up = (r_und > 0).to_numpy()
    out = {}
    for kind, r, name in (("1x", r_und, f"1x {tk}"), ("3x", r_etf, f"3x {LEV[tk]}")):
        r = r.to_numpy()
        long = NOTIONAL * (r - COST[kind])
        short = NOTIONAL * (-r - COST[kind] - BORROW[kind] * j.nights.to_numpy())
        out[name] = (np.where(up, long, short), np.where(up, short, long))
    return out


MODES = {  # iv mode, 0DTE overnight discount, no-free-lunch premium
    "1d": ("1d", False, False),
    "raw": ("vix", False, False),
    "intraday": ("1d", True, False),
    "vrp15": ("1d", False, True),
}


def ticker_ratios(tk: str, atm_one: bool) -> dict:
    """This ticker's market/model extrinsic ratios; atm_one rescales each side so ATM = 1
    (the vrp15 case sets the ATM level itself and keeps only the skew shape)."""
    r = m.xc.ratios(tk)
    if not atm_one:
        return r
    return {(side, name): v / r[(side, "ATM")] for (side, name), v in r.items()}


def option_by_mode(tk: str, window: str) -> dict:
    """{mode: option_dollars(...)} for each pricing assumption (intraday only for 0DTE)."""
    out = {}
    pooled = m.RATIO
    for mode, (iv_mode, intraday, vrp) in MODES.items():
        if intraday and window != "0DTE":
            continue
        m.IV_MODE, zd.INTRADAY = iv_mode, intraday
        m.RATIO = ticker_ratios(tk, atm_one=vrp)
        out[mode] = option_dollars(tk, window, vrp=vrp)
    m.IV_MODE, zd.INTRADAY, m.RATIO = "1d", False, pooled
    return out


def fmt_range(values, f) -> str:
    lo, hi = min(values), max(values)
    return f(lo) if f(lo) == f(hi) else f"{f(lo)} to {f(hi)}"


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    rows, long_rows = [], []
    pct = lambda v: f"{v:.1%}"  # noqa: E731
    two = lambda v: f"{v:.2f}"  # noqa: E731
    usd = lambda v: f"{v:+,.0f}"  # noqa: E731
    for tk in ("SPY", "QQQ"):
        for window, (_, per_year) in WINDOWS.items():
            by_mode = option_by_mode(tk, window)
            for key in by_mode["1d"]:
                st = {mode: stats(*d[key], per_year) for mode, d in by_mode.items()}
                for mode, v in st.items():
                    long_rows.append(dict(ticker=tk, window=window, what=" ".join(key),
                                          pricing=mode, **v))  # fmt: skip
                dr, dw = by_mode["1d"][key]
                be = fmt_range([v["breakeven"] for v in st.values()], pct)
                row = dict(ticker=tk, window=window, what=" ".join(key), size="1 contract",
                           breakeven=be)  # fmt: skip
                for q in QS:
                    col = f"Sharpe {q:.0%}"
                    row[col] = fmt_range([v[col] for v in st.values()], two)
                row["$/yr 60%"] = fmt_range([v["$/yr 60%"] for v in st.values()], usd)
                row["worst trade"] = usd(min(dr.min(), dw.min()))
                rows.append(row)
            for name, (dr, dw) in share_dollars(tk, window).items():
                v = stats(dr, dw, per_year)
                long_rows.append(dict(ticker=tk, window=window, what=f"{name} long/short",
                                      pricing="-", **v))  # fmt: skip
                row = dict(ticker=tk, window=window, what=f"{name} long/short", size="$5k",
                           breakeven=pct(v["breakeven"]))  # fmt: skip
                for q in QS:
                    row[f"Sharpe {q:.0%}"] = two(v[f"Sharpe {q:.0%}"])
                row["$/yr 60%"] = usd(v["$/yr 60%"])
                row["worst trade"] = usd(min(dr.min(), dw.min()))
                rows.append(row)
    pd.DataFrame(long_rows).to_csv(HERE / "compare_all.csv", index=False)
    show = pd.DataFrame(rows)
    print("Option cells: range over pricing (1d, raw, 0DTE intraday, vrp15 = options at 1.15x")
    print("realized vol). Per-ticker quote calibration. Worst trade at 1d pricing.")
    for (tk, window), g in show.groupby(["ticker", "window"], sort=False):
        print(f"\n===== {tk} {window} =====")
        print(g.drop(columns=["ticker", "window"]).to_string(index=False))
