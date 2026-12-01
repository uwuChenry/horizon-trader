"""Overnight persistence / intraday reversal among the 200 largest US stocks (auction to auction).

    uv run python -m horizon_trader.diversifiers.tug_of_war

Pre-registered rules: research/diversifiers/tug_of_war/protocol.md. Signal at the close of t:
21-session sum of log overnight returns. S1: long top 20 / short bottom 20 from the close of t
to the open of t+1. S2: the opposite book from the open of t+1 to its close. S3 = S1 + S2.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs

UNIVERSE = 200
N = 20
WINDOW = 21
BORROW = 0.01


def overnight_signal(adj_open: pd.DataFrame, adj_close: pd.DataFrame, window: int = WINDOW):
    """Row t: sum of log(open_d / close_{d-1}) for d = t-window+1..t (data up to t's open)."""
    on = np.log(adj_open / adj_close.shift(1))
    return on.rolling(window, min_periods=window).sum()


def universe_mask(index: pd.DatetimeIndex, columns, caps: pd.DataFrame, n: int = UNIVERSE):
    """Boolean date x ticker: in the top n by market cap at the latest month-end on or before t."""
    mask = pd.DataFrame(False, index=index, columns=columns)
    ends = sorted(caps["date"].unique())
    for i, d in enumerate(ends):
        top = [t for t in M.top_n(caps[caps["date"] == d], n).index if t in mask.columns]
        nxt = ends[i + 1] if i + 1 < len(ends) else index[-1] + pd.Timedelta(days=1)
        rows = (index >= d) & (index < nxt)
        mask.loc[rows, top] = True
    return mask


def books(signal: pd.DataFrame, mask: pd.DataFrame, valid: pd.DataFrame, n: int = N):
    """Per day t: (top n tickers, bottom n tickers) by signal among eligible names."""
    sig = signal.where(mask & valid)
    top = sig.rank(axis=1, ascending=False, method="first") <= n
    bot = sig.rank(axis=1, ascending=True, method="first") <= n
    enough = sig.notna().sum(axis=1) >= 4 * n
    return top & enough.to_numpy()[:, None], bot & enough.to_numpy()[:, None]


def leg_return(sel: pd.DataFrame, ret: pd.DataFrame) -> pd.Series:
    """Equal-weight mean of ret over selected names (sel aligned to the return's dates)."""
    r = ret.where(sel)
    return r.sum(axis=1) / sel.sum(axis=1).replace(0, np.nan)


def run(data: dict, slip: float = 0.0001) -> dict[str, pd.Series]:
    c, o = data["adj"], data["adj_open"]
    cols = [t for t in data["stock_cols"] if t in c.columns]
    c, o = c[cols], o[cols]
    sig = overnight_signal(o, c)
    mask = universe_mask(c.index, cols, data["caps"])
    # need tomorrow's open and close to exist (else the trade can't be closed in the data)
    valid = o.shift(-1).notna() & c.shift(-1).notna() & c.notna()
    top, bot = books(sig, mask, valid)
    on_next = o.shift(-1) / c - 1  # close t -> open t+1, booked on t+1
    in_next = c.shift(-1) / o.shift(-1) - 1  # open t+1 -> close t+1
    s1 = (leg_return(top, on_next) - leg_return(bot, on_next)).shift(1)
    s2 = (leg_return(bot, in_next) - leg_return(top, in_next)).shift(1)
    # costs per day (fractions of equity). S1 alone: 4x traded (2 legs in at the close, out at
    # the open); S2 alone: 4x; S3: the open and close trades of the two books net to 2x per leg
    # per auction = 8x. Sells are half the traded notional.
    sec = costs.SEC_FEE
    fin = 1.0 * BORROW / 252  # 1x short held overnight (S1, S3)
    s1n = s1 - 4 * slip - 2 * sec - fin
    s2n = s2 - 4 * slip - 2 * sec
    s3n = (1 + s1).mul(1 + s2) - 1 - 8 * slip - 4 * sec - fin
    return {
        "S1": s1n.dropna(),
        "S2": s2n.dropna(),
        "S3": s3n.dropna(),
        "S1 gross": s1.dropna(),
        "S2 gross": s2.dropna(),
        "S3 gross": ((1 + s1) * (1 + s2) - 1).dropna(),
    }


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    print("loading point-in-time panels ...", flush=True)
    data = M.pit_data()
    res = {k: run(data, s) for k, s in {"1bp": 0.0001, "0bp": 0.0, "3bp": 0.0003}.items()}
    base = res["1bp"]
    rows = []
    for name in ("S1", "S2", "S3"):
        r = base[name]
        g = base[f"{name} gross"]
        v = E.evaluate(r, streams, name)
        print(E.report(v, name), "\n")
        ch = v.checks
        rows.append(
            {
                "strategy": name,
                "from": r.index[0].date(),
                "gross bps/day": g.mean() * 1e4,
                "gross t": g.mean() / g.std() * np.sqrt(len(g)),
                **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "Sharpe h1": ch["sharpe_h1"],
                "Sharpe h2": ch["sharpe_h2"],
                "Sharpe @0bp": E.stats(res["0bp"][name], rf)["Sharpe"],
                "Sharpe @3bp": E.stats(res["3bp"][name], rf)["Sharpe"],
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "corr SPY": v.corr.get("SPY"),
                "corr orb": v.corr.get("orb"),
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "verdict": v.status,
            }
        )
    table = pd.DataFrame(rows).set_index("strategy")
    with pd.option_context("display.width", 260, "display.max_columns", 30):
        print(table.round(3).to_string())
        yrs = pd.DataFrame(
            {
                k: base[k].groupby(base[k].index.year).mean() * 1e4
                for k in ("S1 gross", "S2 gross", "S3 gross")
            }
        )
        print("mean gross bps/day by year\n", yrs.round(2).to_string())
    table.to_csv(S.cache_dir() / "tug_of_war.csv")
    yrs.to_csv(S.cache_dir() / "tug_of_war_yearly.csv")


if __name__ == "__main__":
    main()
