"""Noise-area intraday momentum (market_momentum.py, unchanged) on bond, gold and commodity ETFs.

    uv run python -m horizon_trader.diversifiers.cross_asset_noise

Pre-registered rules: research/diversifiers/cross_asset_noise/protocol.md. Builds the
market_momentum minute/day caches for several tickers in ONE pass over the Massive minute files,
then runs the noise strategy at the overlay setting (2% daily vol target, 1.5x cap, 0.5c).
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.datasources import massive
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.intraday import features as F
from horizon_trader.intraday import market_momentum as MM

PRIMARY = ("TLT", "GLD")
EXTRA = ("IEF", "SLV", "USO")
CAPITAL = 15_000.0
PUBLISHED = "2024-05-15"


def build_caches(tickers) -> None:
    """Write derived/minute_<T>.parquet and day_<T>.parquet (market_momentum's format) for every
    ticker lacking one, reading each Massive minute file once."""
    todo = [t for t in tickers if not MM._derived_path(f"day_{t}").exists()]
    if not todo:
        return
    day_files = set(massive.local_days("day"))
    days = [d for d in massive.local_days("minute") if d in day_files]
    mins, dailies = [], []
    for i, d in enumerate(days):
        start = F.session_open(d)
        window = [("ticker", "in", todo), ("ts", ">=", start), ("ts", "<", start + MM.CLOSE)]
        mins.append(
            pd.read_parquet(massive.local_path("minute", d), filters=window).assign(
                date=pd.Timestamp(d)
            )
        )
        dailies.append(massive.load_day(d, "day", todo).assign(date=pd.Timestamp(d)))
        if (i + 1) % 250 == 0:
            print(f"  read {i + 1}/{len(days)} days", flush=True)
    minute, daily = pd.concat(mins, ignore_index=True), pd.concat(dailies, ignore_index=True)
    for t in todo:
        minute[minute["ticker"] == t].reset_index(drop=True).to_parquet(
            MM._derived_path(f"minute_{t}"), index=False
        )
        daily[daily["ticker"] == t].reset_index(drop=True).to_parquet(
            MM._derived_path(f"day_{t}"), index=False
        )


def sleeve(ticker: str, slippage: float = 0.005) -> tuple[pd.Series, pd.DataFrame]:
    MM.PLANS.setdefault("zero", S.ZERO)
    bars, cal, strategies = MM.build(ticker)
    cal = cal[cal >= S.INTRADAY_START]
    t = strategies["noise"]
    acct = MM.Account(equity=CAPITAL, plan="zero", slippage=slippage, vol_target=0.02, leverage=1.5)
    eq, fills = MM.run_portfolio(t[t["date"].isin(cal)], bars.daily, acct, cal)
    return eq.pct_change().dropna(), t[t["date"].isin(cal)]


def signal_stats(trades: pd.DataFrame) -> dict:
    """Unlevered gross return per trade (bps) and its t, before costs."""
    r = trades["side"] * (trades["exit_px"] / trades["entry_px"] - 1)
    daily = r.groupby(trades["date"]).sum()
    return {
        "trades": len(r),
        "bps/trade": r.mean() * 1e4,
        "t daily": daily.mean() / daily.std() * len(daily) ** 0.5,
    }


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    build_caches(PRIMARY + EXTRA)
    rets, rows = {}, []
    for tk in PRIMARY + EXTRA:
        r, trades = sleeve(tk)
        r1, _ = sleeve(tk, 0.01)
        rets[tk] = r
        pre, post = r.loc[:PUBLISHED], r.loc[PUBLISHED:]
        rows.append(
            {
                "sleeve": tk,
                **E.stats(r, rf),
                "Sharpe pre-pub": E.stats(pre, rf)["Sharpe"],
                "Sharpe post-pub": E.stats(post, rf)["Sharpe"],
                "Sharpe @1c": E.stats(r1, rf)["Sharpe"],
                "corr qqq_noise": r.corr(streams["qqq_noise"].reindex(r.index)),
                "corr book": r.corr(streams["book"].reindex(r.index)),
                **{f"signal {k}": v for k, v in signal_stats(trades).items()},
            }
        )
    both = pd.concat([rets[t] for t in PRIMARY], axis=1).fillna(0.0).mean(axis=1)
    v = E.evaluate(both, streams, "TLT+GLD noise")
    print(E.report(v, "TLT+GLD noise (primary)"), "\n")
    pre, post = both.loc[:PUBLISHED], both.loc[PUBLISHED:]
    rows.append(
        {
            "sleeve": "TLT+GLD (primary)",
            **E.stats(both, rf),
            "Sharpe pre-pub": E.stats(pre, rf)["Sharpe"],
            "Sharpe post-pub": E.stats(post, rf)["Sharpe"],
            "corr qqq_noise": both.corr(streams["qqq_noise"].reindex(both.index)),
            "corr book": both.corr(streams["book"].reindex(both.index)),
            "verdict": v.status,
        }
    )
    table = pd.DataFrame(rows).set_index("sleeve")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(table.round(3).to_string())
        yrs = pd.DataFrame(
            {
                k: (1 + x).groupby(x.index.year).prod() - 1
                for k, x in {**rets, "TLT+GLD": both}.items()
            }
        )
        print(yrs.map(lambda x: f"{x:.1%}").to_string())
    table.to_csv(S.cache_dir() / "cross_asset_noise.csv")
    yrs.to_csv(S.cache_dir() / "cross_asset_noise_yearly.csv")


if __name__ == "__main__":
    main()
