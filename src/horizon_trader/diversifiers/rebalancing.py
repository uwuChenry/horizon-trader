"""Front-running 60/40 rebalancing (Harvey, Mazzoleni & Melone, NBER w33554), long/short SPY vs IEF.

    uv run python -m horizon_trader.diversifiers.rebalancing

Pre-registered rules: research/diversifiers/rebalancing_frontrun/protocol.md. Signals follow the
paper's Appendix B; the strategy weight its Section 4: w = 0.5 * (-Threshold / 1.5%) + 0.5 *
CalMod, long SPY / short IEF when w > 0. P2 (signal at close t, traded at the next open) decides.
"""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs

TARGET = 0.60
DELTAS = np.round(np.arange(0.0, 0.0251, 0.001), 4)  # 0%, 0.1%, ..., 2.5%
THRESH_SCALE = 0.015
LAST_WEEK = 5
CAP = 1.0
SLIPPAGE = 0.0005
BORROW = 0.005  # per year on the short leg
PAPER_END = "2023-03-17"
START = "2002-08-01"


def _drift(w, rs, rb):
    up = w * (1 + rs)
    return up / (up + (1 - w) * (1 + rb))


def threshold_signal(rs: pd.Series, rb: pd.Series, deltas=DELTAS) -> pd.Series:
    """Mean over bands d of (w - 60%) for a 60/40 portfolio that resets to 60% on day t+1 when
    |w_t - 60%| >= d (Appendix B.1). Row t uses returns up to t only."""
    a, b = rs.to_numpy(), rb.to_numpy()
    w = np.full(len(deltas), TARGET)
    out = np.empty(len(a))
    for i in range(len(a)):
        if i > 0:
            reset = np.abs(w - TARGET) >= deltas
            w = np.where(reset, TARGET, _drift(w, a[i], b[i]))
        out[i] = (w - TARGET).mean()
    return pd.Series(out, index=rs.index)


def calendar_signal(rs: pd.Series, rb: pd.Series) -> pd.Series:
    """w - 60% for a 60/40 portfolio reset to 60% on each month's first business day (B.2)."""
    a, b = rs.to_numpy(), rb.to_numpy()
    first = month_first(rs.index)
    w, out = TARGET, np.empty(len(a))
    for i in range(len(a)):
        w = TARGET if (i == 0 or first[i]) else _drift(w, a[i], b[i])
        out[i] = w - TARGET
    return pd.Series(out, index=rs.index)


def month_first(index: pd.DatetimeIndex) -> np.ndarray:
    m = index.to_period("M")
    return np.r_[True, m[1:] != m[:-1]]


def sessions_left(index: pd.DatetimeIndex) -> np.ndarray:
    """Trading sessions remaining in the month after each date (0 on the month's last session).
    The final, possibly incomplete month is completed with the NYSE holiday calendar, which is
    published in advance, so this is known at time t."""
    from horizon_trader.ops.jobs import NYSE_HOLIDAYS

    last = index[-1].date()
    extra, d = [], last + timedelta(days=1)
    while d.month == last.month:
        if d.weekday() < 5 and d not in NYSE_HOLIDAYS:
            extra.append(pd.Timestamp(d))
        d += timedelta(days=1)
    full = index.append(pd.DatetimeIndex(extra))
    m = pd.Series(full.to_period("M"), index=full)
    left = m.groupby(m).cumcount(ascending=False).to_numpy()
    return left[: len(index)]


def calendar_mod(cal: pd.Series) -> pd.Series:
    """sign(-Calendar) in the month's last 5 sessions; on a month's first session, the sign of the
    Calendar signal on the previous month's 5th-to-last session (the reversal); else 0."""
    left = sessions_left(cal.index)
    first = month_first(cal.index)
    out = np.zeros(len(cal))
    window_start = np.nan
    for i, (c, lft) in enumerate(zip(cal.to_numpy(), left, strict=True)):
        if lft == LAST_WEEK - 1:
            window_start = c
        if lft < LAST_WEEK:
            out[i] = np.sign(-c)
        elif first[i] and i > 0 and not np.isnan(window_start):
            out[i] = np.sign(window_start)
    return pd.Series(out, index=cal.index)


def strategy_weight(rs: pd.Series, rb: pd.Series, parts: str = "both") -> pd.Series:
    th = -threshold_signal(rs, rb) / THRESH_SCALE
    cm = calendar_mod(calendar_signal(rs, rb))
    if parts == "threshold":
        return 0.5 * th
    if parts == "calendar":
        return 0.5 * cm
    return 0.5 * th + 0.5 * cm


def run(
    w: pd.Series,
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    timing: str,
    cap: float | None = CAP,
    slippage: float = SLIPPAGE,
    borrow: float = BORROW,
    with_costs: bool = True,
) -> pd.Series:
    """Daily returns of +w SPY / -w IEF. timing 'close': w_t earns close t -> close t+1 (needs a
    near-close signal and MOC orders). timing 'open': w_t is traded at the open of t+1 and earns
    open t+1 -> open t+2, booked on day t+1 (open t+1 -> close t+1) and day t+2 (close t+1 ->
    open t+2)."""
    if cap is not None:
        w = w.clip(-cap, cap)
    rs_c, rb_c = closes["SPY"].pct_change(), closes["IEF"].pct_change()
    if timing == "close":
        pos = w.shift(1)  # held over day t+1
        gross = pos * (rs_c - rb_c)
        traded = w.diff().abs()  # traded at close t, cost booked on day t
        cost_day = traded
    else:
        # day t+1: open->close with w_t; overnight close t+1 -> open t+2 also with w_t
        o_s = closes["SPY"] / opens["SPY"] - 1
        o_b = closes["IEF"] / opens["IEF"] - 1
        n_s = opens["SPY"] / closes["SPY"].shift(1) - 1
        n_b = opens["IEF"] / closes["IEF"].shift(1) - 1
        pos_day = w.shift(1)  # entered at today's open
        pos_night = w.shift(2)  # still held from yesterday's open until today's open
        # day d: overnight leg (held since open d-1, w_{d-2}) then intraday leg (w_{d-1})
        gross = (1 + pos_night * (n_s - n_b)) * (1 + pos_day * (o_s - o_b)) - 1
        cost_day = w.shift(1).diff().abs()  # traded at today's open
    if not with_costs:
        return gross.dropna()
    sell_fee = costs.SEC_FEE  # on the sold notional, both legs
    c = cost_day.fillna(0.0) * 2 * (slippage + 0.5 * sell_fee)
    held = (w.shift(1) if timing == "close" else w.shift(2)).abs().fillna(0.0)
    fin = held * borrow / 252
    return (gross - c - fin).dropna()


def load(start: str = START) -> tuple[pd.DataFrame, pd.DataFrame]:
    bars = load_bars(["SPY", "IEF"])
    opens = bars["open"][["SPY", "IEF"]].dropna()
    closes = bars["close"][["SPY", "IEF"]].dropna()
    idx = opens.index.intersection(closes.index)
    return opens.loc[idx], closes.loc[idx]


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    opens, closes = load()
    rs, rb = closes["SPY"].pct_change().fillna(0.0), closes["IEF"].pct_change().fillna(0.0)
    w = strategy_weight(rs, rb)
    variants = {
        "P0 replication (close timing, uncapped, gross)": run(
            w, opens, closes, "close", cap=None, with_costs=False
        ),
        "P1 MOC timing, capped, net": run(w, opens, closes, "close"),
        "P2 next open, capped, net (PRIMARY)": run(w, opens, closes, "open"),
        "P2 threshold half only": run(strategy_weight(rs, rb, "threshold"), opens, closes, "open"),
        "P2 calendar half only": run(strategy_weight(rs, rb, "calendar"), opens, closes, "open"),
        "P2 at 1 bp slippage": run(w, opens, closes, "open", slippage=0.0001),
        "P1 at 1 bp slippage": run(w, opens, closes, "close", slippage=0.0001),
    }
    rows = []
    for name, r in variants.items():
        r = r.loc[START:]
        ins, oos = r.loc[:PAPER_END], r.loc[PAPER_END:].iloc[1:]
        si, so, sa = E.stats(ins, rf), E.stats(oos, rf), E.stats(r, rf)
        row = {
            "variant": name,
            "CAGR": sa["CAGR"],
            "Sharpe": sa["Sharpe"],
            "t": sa["t"],
            "vol": sa["vol"],
            "max_DD": sa["max_DD"],
            "Sharpe to 2023-03": si["Sharpe"],
            "Sharpe 2023-03+": so["Sharpe"],
            "CAGR 2023-03+": so["CAGR"],
            "corr SPY": r.corr(streams["SPY"].reindex(r.index)),
        }
        if name.startswith("P2 next open") or name.startswith("P1 MOC"):
            v = E.evaluate(r, streams, name.split(",")[0])
            print(E.report(v, name), "\n")
            ch = v.checks
            row |= {
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "rules": v.status,
            }
        rows.append(row)
    table = pd.DataFrame(rows).set_index("variant")
    turnover = w.clip(-CAP, CAP).diff().abs().mean() * 252
    with pd.option_context("display.width", 260, "display.max_columns", 30):
        print(table.round(3).to_string())
    print(
        f"P1/P2 one-leg turnover: {turnover:.1f}x equity per year; mean |w| "
        f"{w.clip(-CAP, CAP).abs().mean():.2f}; share of days |w|>0.05: "
        f"{(w.clip(-CAP, CAP).abs() > 0.05).mean():.0%}"
    )
    p2 = variants["P2 next open, capped, net (PRIMARY)"].loc[START:]
    print((1 + p2).groupby(p2.index.year).prod().sub(1).map("{:.1%}".format).to_string())
    table.to_csv(S.cache_dir() / "rebalancing.csv")


if __name__ == "__main__":
    main()
