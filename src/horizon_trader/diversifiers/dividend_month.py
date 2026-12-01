"""The dividend-month premium (Hartzmark & Solomon 2013), point-in-time top 200, dollar-neutral.

    uv run python -m horizon_trader.diversifiers.dividend_month

Pre-registered rules: research/diversifiers/dividend_month/protocol.md. Predicted payer in month
m = an ex-dividend date in month m-12. Long predicted payers / short the rest each month (next
open), dividends credited to longs and charged to shorts on ex-dates. Dividend histories come
from yfinance (cached by a fetch script into data/research/diversifiers/dividends_top200.parquet);
16 tickers unknown to yfinance (renamed or delisted) are excluded.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends, run_weights
from horizon_trader.diversifiers.tug_of_war import universe_mask

SLIP, BORROW = 0.0002, 0.01


def predicted_payers(divs: pd.DataFrame, month: pd.Period) -> set[str]:
    """Tickers with an ex-date in the same month one year earlier (known a year ahead)."""
    m12 = month - 12
    return set(divs.loc[divs["ex_date"].dt.to_period("M") == m12, "ticker"])


def monthly_targets(divs, mask: pd.DataFrame, ends, exclude: set[str]) -> pd.DataFrame:
    rows = {}
    for d in ends:
        uni = [t for t in mask.columns[mask.loc[d].to_numpy()] if t not in exclude]
        pay = predicted_payers(divs, (d + pd.offsets.MonthBegin(1)).to_period("M"))
        longs = [t for t in uni if t in pay]
        shorts = [t for t in uni if t not in pay]
        if len(longs) < 10 or len(shorts) < 10:
            continue
        w = pd.Series(0.0, index=mask.columns)
        w[longs] = 1.0 / len(longs)
        w[shorts] = -1.0 / len(shorts)
        rows[d] = w
    return pd.DataFrame(rows).T


def dividend_pnl(tw: pd.DataFrame, divs: pd.DataFrame, closes: pd.DataFrame, tax: float = 0.0):
    """Daily dividend P&L of the monthly weights (held flat over the month; drift ignored):
    longs receive (1 - tax) x dividend / previous close, shorts pay the full dividend."""
    idx = closes.index
    pnl = pd.Series(0.0, index=idx)
    prev = closes.shift(1)
    dates = list(tw.index)
    for row in divs.itertuples():
        if row.ticker not in tw.columns or row.ex_date not in idx:
            continue
        k = np.searchsorted(dates, row.ex_date, side="left") - 1  # formed before the ex-date
        if k < 0:
            continue
        w = tw.iat[k, tw.columns.get_loc(row.ticker)]
        p = prev.at[row.ex_date, row.ticker]
        if w == 0 or not np.isfinite(p) or p <= 0:
            continue
        pnl.at[row.ex_date] += w * row.amount / p * ((1 - tax) if w > 0 else 1.0)
    return pnl


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    divs = pd.read_parquet(S.cache_dir() / "dividends_top200.parquet")
    exclude = set(pd.read_parquet(S.cache_dir() / "dividends_unknown.parquet")["ticker"])
    data = M.pit_data()
    c, o = data["adj"], data["adj_open"]
    cols = [t for t in data["stock_cols"] if t in c.columns]
    mask = universe_mask(c.index, cols, data["caps"])
    ends = [d for d in month_ends(c.index)[:-1] if d >= pd.Timestamp("2021-12-31")]
    tw = monthly_targets(divs, mask[cols], ends, exclude)
    names = list(tw.columns[(tw != 0).any()])
    tw = tw[names]
    px, turn = run_weights(tw, o[names], c[names], SLIP, BORROW)
    dv = dividend_pnl(tw, divs, c[names]).reindex(px.index).fillna(0.0)
    dv_tax = dividend_pnl(tw, divs, c[names], tax=0.30).reindex(px.index).fillna(0.0)
    px5, _ = run_weights(tw, o[names], c[names], 0.0005, BORROW)
    r, r_tax, r5 = px + dv, px + dv_tax, px5 + dv

    hits, n = 0, 0
    for d in tw.index:
        m = (d + pd.offsets.MonthBegin(1)).to_period("M")
        longs = set(tw.columns[tw.loc[d] > 0])
        actual = set(divs.loc[divs["ex_date"].dt.to_period("M") == m, "ticker"])
        hits += len(longs & actual)
        n += len(longs)
    v = E.evaluate(r, streams, "dividend month")
    print(E.report(v, "dividend month (price + dividends)"), "\n")
    print(
        f"predicted payers that paid in the month: {hits}/{n} = {hits / max(n, 1):.0%}; "
        f"mean longs {np.mean([(tw.loc[d] > 0).sum() for d in tw.index]):.0f}, shorts "
        f"{np.mean([(tw.loc[d] < 0).sum() for d in tw.index]):.0f}"
    )
    print(
        f"price-only Sharpe {E.stats(px, rf)['Sharpe']:.2f}; "
        f"dividend leg {dv.sum() / (len(dv) / 252):.2%}/yr; "
        f"with 30% withholding Sharpe {E.stats(r_tax, rf)['Sharpe']:.2f}; @5bp "
        f"{E.stats(r5, rf)['Sharpe']:.2f}; turnover {turn.sum() / (len(r) / 252):.1f}x/yr"
    )
    yr = (1 + r).groupby(r.index.year).prod() - 1
    print(yr.map("{:.1%}".format).to_string())
    pd.DataFrame([{**v.checks, "verdict": v.status}]).to_csv(S.cache_dir() / "dividend_month.csv")


if __name__ == "__main__":
    main()
