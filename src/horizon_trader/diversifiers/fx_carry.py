"""G10 currency carry with CurrencyShares ETFs.

    uv run python -m horizon_trader.diversifiers.fx_carry

Pre-registered rules: research/diversifiers/fx_carry/protocol.md, amendment 1 (FRED refused
connections): carry = each ETF's trailing 12-month distributions / price, known at each date;
long the 2 highest-yield currencies, short the 2 lowest; tied currencies at a leg's boundary
share that leg's weight.
"""

from __future__ import annotations

import io
import urllib.request

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends, run_weights

ETF = {"AU": "FXA", "CA": "FXC", "GB": "FXB", "EZ": "FXE", "JP": "FXY", "CH": "FXF"}
LAG_MONTHS = 2
SLIP, BORROW = 0.0005, 0.01
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"


def rates(refresh: bool = False) -> pd.DataFrame:
    """Monthly 3-month interbank rates (%), columns = ETF tickers, index = reference month."""
    path = S.cache_dir() / "oecd_ir3m.parquet"
    if refresh or not path.exists():
        cols = {}
        for c, etf in ETF.items():
            sid = f"IR3TIB01{c}M156N"
            req = urllib.request.Request(FRED.format(sid), headers={"User-Agent": "research"})
            with urllib.request.urlopen(req, timeout=120) as f:
                df = pd.read_csv(io.StringIO(f.read().decode()))
            df.columns = ["date", "rate"]
            df["rate"] = pd.to_numeric(df["rate"], errors="coerce")
            cols[etf] = df.set_index(pd.to_datetime(df["date"]))["rate"]
        pd.DataFrame(cols).to_parquet(path)
    return pd.read_parquet(path)


def known_at(r: pd.DataFrame, dates: pd.DatetimeIndex, lag: int = LAG_MONTHS) -> pd.DataFrame:
    """The latest rate known on each date: reference month m is usable from the end of m+lag."""
    avail = r.copy()
    avail.index = (r.index.to_period("M") + lag).to_timestamp(how="end").normalize()
    return avail.reindex(avail.index.union(dates)).ffill().reindex(dates)


def payout_yield(divs: dict[str, pd.Series], closes: pd.DataFrame, dates) -> pd.DataFrame:
    """Trailing 365-day sum of distributions (ex-date <= t) / close on t, per ETF."""
    out = {}
    for t in closes.columns:
        d = divs.get(t, pd.Series(dtype=float))
        d.index = pd.DatetimeIndex(d.index).tz_localize(None)
        vals = []
        for day in dates:
            paid = d[(d.index > day - pd.Timedelta(days=365)) & (d.index <= day)].sum()
            vals.append(paid / closes[t].asof(day))
        out[t] = vals
    return pd.DataFrame(out, index=dates)


def _leg(x: pd.Series, k: int, largest: bool) -> pd.Series:
    """Weights summing to 1 over the k extreme names; ties at the boundary share equally."""
    s = x.sort_values(ascending=not largest)
    cut = s.iloc[k - 1]
    inside = s[(s > cut) if largest else (s < cut)]
    tied = s[s == cut]
    w = pd.Series(1.0, index=inside.index)
    if len(tied):
        w = pd.concat([w, pd.Series((k - len(inside)) / len(tied), index=tied.index)])
    return w / w.sum()


def targets(r_known: pd.DataFrame, long_only: bool = False) -> pd.DataFrame:
    rows = {}
    for d, row in r_known.iterrows():
        x = row.dropna()
        if len(x) < 6:
            continue
        w = pd.Series(0.0, index=r_known.columns)
        lw = _leg(x, 2, True)
        w[lw.index] += lw.to_numpy()
        if not long_only:
            sw = _leg(x, 2, False)
            w[sw.index] -= sw.to_numpy()
        rows[d] = w
    return pd.DataFrame(rows).T


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    tick = list(ETF.values())
    bars = load_bars(tick)
    c, o = bars["close"][tick], bars["open"][tick]
    start = c.apply(lambda s: s.first_valid_index()).max() + pd.Timedelta(days=365)
    ends = month_ends(c.index)
    ends = ends[ends >= start]
    import yfinance as yf

    divs = {t: yf.Ticker(t).dividends for t in tick}
    rk = payout_yield(divs, c, ends)
    rows = []
    for name, lo in (
        ("C1 long top 2 / short bottom 2 (primary)", False),
        ("C2 long top 2 only (has USD exposure)", True),
    ):
        tw = targets(rk, lo)
        r, turn = run_weights(tw, o, c, SLIP, BORROW)
        r10, _ = run_weights(tw, o, c, 2 * SLIP, BORROW)
        v = E.evaluate(r, streams, name.split()[0])
        print(E.report(v, name), "\n")
        ch = v.checks
        y = (1 + r).groupby(r.index.year).prod() - 1
        spy = streams["SPY"].reindex(r.index)
        worst = spy <= spy.quantile(0.05)
        rows.append(
            {
                "variant": name,
                "from": r.index[0].date(),
                **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "Sharpe h1": ch["sharpe_h1"],
                "Sharpe h2": ch["sharpe_h2"],
                "Sharpe @10bp": E.stats(r10, rf)["Sharpe"],
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "corr SPY": v.corr.get("SPY"),
                "mean on SPY worst 5%": r[worst].mean(),
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "2008": y.get(2008),
                "2022": y.get(2022),
                "verdict": v.status if "primary" in name else "reported",
            }
        )
    longs = targets(rk).apply(lambda w: ",".join(w[w > 0].index), axis=1)
    print("most common long pair:", longs.value_counts().head(3).to_dict())
    table = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(table.round(3).to_string())
    table.to_csv(S.cache_dir() / "fx_carry.csv")


if __name__ == "__main__":
    main()
