"""Short-term reversal among the 200 largest US stocks, dollar-neutral, traded at the open.

    uv run python -m horizon_trader.diversifiers.st_reversal

Pre-registered rules: research/diversifiers/st_reversal/protocol.md. R1 weekly raw 5-session
reversal (primary), R2 within 2-digit SIC industry, R3 monthly 21-session; long the bottom 20,
short the top 20, formed at the week's (month's) last close, traded at the next open.
"""

from __future__ import annotations

import gzip
import json

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.datasources import sec
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends, run_weights
from horizon_trader.diversifiers.tug_of_war import universe_mask

N = 20
BORROW = 0.01


def week_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period("W-FRI")).max().to_numpy())


def sic_map(caps: pd.DataFrame) -> pd.Series:
    """ticker -> 2-digit SIC from cached SEC submissions (latest CIK per ticker)."""
    cik = caps.sort_values("date").groupby("ticker")["cik"].last().dropna()
    out = {}
    for t, c in cik.items():
        if not str(c).strip().isdigit():
            continue
        p = sec.sec_dir() / "submissions" / f"CIK{str(int(c)).zfill(10)}.json.gz"
        if not p.exists():
            continue
        with gzip.open(p, "rt", encoding="utf-8") as f:
            sic = str(json.load(f).get("sic") or "")
        if sic.isdigit():
            out[t] = sic.zfill(4)[:2]
    return pd.Series(out)


def industry_adjust(sig: pd.DataFrame, mask: pd.DataFrame, sic: pd.Series) -> pd.DataFrame:
    """Signal minus its 2-digit SIC group's mean within the universe (groups < 3: universe mean)."""
    s = sig.where(mask)
    groups = pd.Series(
        sic.reindex(s.columns).fillna("na:" + s.columns.to_series()).to_numpy(), index=s.columns
    )
    out = s.copy()
    for d in s.index:
        row = s.loc[d].dropna()
        if row.empty:
            continue
        g = groups.reindex(row.index)
        means = row.groupby(g).transform("mean")
        counts = row.groupby(g).transform("count")
        means = means.where(counts >= 3, row.mean())
        out.loc[d, row.index] = row - means
    return out


def targets_from(sig: pd.DataFrame, dates: pd.DatetimeIndex, n: int = N) -> pd.DataFrame:
    """Long the bottom n (losers), short the top n (winners), 1/n each, on formation dates."""
    rows = {}
    for d in dates:
        row = sig.loc[d].dropna()
        if len(row) < 4 * n:
            continue
        w = pd.Series(0.0, index=row.index)
        w[row.nsmallest(n).index] = 1.0 / n
        w[row.nlargest(n).index] = -1.0 / n
        rows[d] = w[w != 0]
    t = pd.DataFrame(rows).T.fillna(0.0)
    return t


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    print("loading point-in-time panels ...", flush=True)
    data = M.pit_data()
    c, o = data["adj"], data["adj_open"]
    cols = [t for t in data["stock_cols"] if t in c.columns]
    c, o = c[cols], o[cols]
    mask = universe_mask(c.index, cols, data["caps"])
    tradable = o.shift(-1).notna() & c.notna()
    sic = sic_map(data["caps"])
    print(f"SIC codes for {len(sic)} tickers", flush=True)
    r5 = (c / c.shift(5) - 1).where(mask & tradable)
    r21 = (c / c.shift(21) - 1).where(mask & tradable)
    weeks = week_ends(c.index)[:-1]
    months = month_ends(c.index)[:-1]
    specs = {
        "R1 weekly raw": (r5, weeks),
        "R2 weekly within-industry": (industry_adjust(r5, mask & tradable, sic), weeks),
        "R3 monthly raw": (r21, months),
    }
    rows, curves = [], {}
    for name, (sig, dates) in specs.items():
        tw = targets_from(sig, dates)
        names = list(tw.columns)
        args = (tw, o[names], c[names])
        r, turn = run_weights(*args, slippage=0.0001, borrow=BORROW)
        g, _ = run_weights(*args, slippage=0.0, borrow=0.0, sell_fee=0.0)
        r0, _ = run_weights(*args, slippage=0.0, borrow=BORROW)
        r5b, _ = run_weights(*args, slippage=0.0005, borrow=BORROW)
        curves[name] = r
        v = E.evaluate(r, streams, name.split()[0])
        print(E.report(v, name), "\n")
        ch = v.checks
        per = 52 if "weekly" in name else 12
        rows.append(
            {
                "strategy": name,
                "from": r.index[0].date(),
                "gross bps/period": g.mean() * 252 / per * 1e4,
                "gross t": g.mean() / g.std() * np.sqrt(len(g)),
                **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "Sharpe h1": ch["sharpe_h1"],
                "Sharpe h2": ch["sharpe_h2"],
                "Sharpe @0bp": E.stats(r0, rf)["Sharpe"],
                "Sharpe @5bp": E.stats(r5b, rf)["Sharpe"],
                "turnover/yr": turn.sum() / (len(r) / 252),
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "corr winners": v.corr.get("winners"),
                "corr SPY": v.corr.get("SPY"),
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
        yrs = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in curves.items()})
        print(yrs.map(lambda x: f"{x:.1%}").to_string())
    table.to_csv(S.cache_dir() / "st_reversal.csv")
    yrs.to_csv(S.cache_dir() / "st_reversal_yearly.csv")


if __name__ == "__main__":
    main()
