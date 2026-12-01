"""Reference daily return streams of the strategies we already run (diversifier study cache).

    uv run python -m horizon_trader.diversifiers.streams [--rebuild]

Every candidate in research/diversifiers/ is judged by what it adds to these, not by its own
Sharpe. Streams (daily simple returns, NaN where a stream has no data yet):

  book_live    config/settings.yaml (the four-sleeve book running in shadow/Alpaca paper)
  book         V3 without RSI(2): risk parity for trend + vol-managed QQQ (the recommended book,
               research/book_upgrade_15k step S2), unlevered
  orb          ORB baseline: top-1, 1 ATR stop, stop-limit entry, measured stop slippage, 1x cap
  qqq_noise    QQQ noise-area momentum: 2% vol target, 1.5x cap, 0.5c slippage
  winners      12-1 momentum, top 10 of the point-in-time 200 largest (price only), monthly
  SPY QQQ TLT GLD   buy and hold (dividend-adjusted, yfinance)
  rf           daily T-bill return (^IRX, lagged a day)

All at $15k with $0 commission (SEC/FINRA fees and 5 bps or the strategy's own slippage kept),
the setup of research/book_upgrade_15k. The cache lives in data/research/diversifiers/.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from horizon_trader.config import REPO_ROOT, data_dir, load_settings
from horizon_trader.execution import costs

ZERO = costs.CostModel(
    per_share=0.0, min_per_order=0.0, sec_fee_rate=costs.SEC_FEE, taf_per_share=costs.FINRA_TAF
)
costs.IBKR_PLANS.setdefault("zero", ZERO)

CAPITAL = 15_000.0
BOOK_START = "2008-01-01"
INTRADAY_START = "2021-11-15"
V3 = REPO_ROOT / "config" / "experiments" / "riskparity_volmanaged_qqq.yaml"
DROP = "swing_meanrev"
BUDGET = 0.90
ETFS = ("SPY", "QQQ", "TLT", "GLD")


def cache_dir() -> Path:
    d = data_dir() / "research" / "diversifiers"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _book(config: Path | None, drop: str | None) -> pd.Series:
    from horizon_trader.backtest import run as R
    from horizon_trader.portfolio import apply_risk_limits, combine_history
    from horizon_trader.sleeves import build_sleeve

    settings = load_settings(config) if config else load_settings()
    settings.account.starting_cash = CAPITAL
    settings.costs.plan = "zero"
    bars = R.load_universe_bars(settings)
    closes = bars["close"]
    hist = {n: build_sleeve(n, c).weights_history(closes) for n, c in settings.sleeves.items()}
    alloc = {n: c.allocation for n, c in settings.sleeves.items()}
    if drop:
        hist = {n: h for n, h in hist.items() if n != drop}
        kept = sum(alloc[n] for n in hist)
        alloc = {n: alloc[n] * BUDGET / kept for n in hist}
    targets = apply_risk_limits(combine_history(hist, alloc), settings.risk)
    eq = R.run_targets(targets, bars, BOOK_START, settings).equity
    return eq.pct_change().dropna()


def _intraday() -> tuple[pd.Series, pd.Series]:
    from horizon_trader.intraday import market_momentum as MM
    from horizon_trader.intraday import orb
    from horizon_trader.intraday import orb_ideas as I

    orb.PLANS.setdefault("zero", ZERO)
    trades = orb.build_trades(I.RULES)
    cal = pd.DatetimeIndex(sorted(trades["date"].unique()))
    cal = cal[cal >= INTRADAY_START]
    picks = I.select(trades, I.IDEAS[0], pd.Series(dtype=int))
    trig = picks[picks["triggered"].astype(bool)]
    keys = sorted({(r.date, r.ticker) for r in trig.itertuples()})
    sim = I.simulate(picks, I.IDEAS[0], I.Bars.load(trades, keys))
    acct = orb.Account(equity=CAPITAL, top_n=1, plan="zero", slippage=None, leverage=1.0)
    orb_eq, _ = orb.run_portfolio(sim[sim["date"].isin(cal)], acct, cal)

    qbars, qcal, strategies = MM.build("QQQ")
    qcal = qcal[qcal >= INTRADAY_START]
    t = strategies["noise"]
    qacct = MM.Account(equity=CAPITAL, plan="zero", slippage=0.005, vol_target=0.02, leverage=1.5)
    q_eq, _ = MM.run_portfolio(t[t["date"].isin(qcal)], qbars.daily, qacct, qcal)
    return orb_eq.pct_change().dropna(), q_eq.pct_change().dropna()


def _winners() -> pd.Series:
    from horizon_trader.backtest import megacap as M
    from horizon_trader.backtest import winners as W
    from horizon_trader.backtest.sim import simulate
    from horizon_trader.config import ExecutionSettings

    data = M.pit_data()
    sched = W.schedules(data, 252, 21, 10)
    names = sorted(set().union(*[s.index for s in sched.values()]))
    idx = data["adj"].index
    targets = pd.DataFrame(0.0, index=idx, columns=names)
    dates = sorted(sched)
    for i, d in enumerate(dates):
        end = dates[i + 1] if i + 1 < len(dates) else idx[-1] + pd.Timedelta(days=1)
        targets.loc[(idx >= d) & (idx < end), sched[d].index] = 1.0 / len(sched[d])
    targets = targets[targets.index >= dates[0]]
    res = simulate(
        targets,
        data["adj_open"].loc[targets.index, names],
        data["adj"].loc[targets.index, names],
        CAPITAL,
        ExecutionSettings(),
        costs.ibkr_costs("zero", 5.0),
    )
    return res.equity.pct_change().dropna()


def build() -> pd.DataFrame:
    from horizon_trader.datasources.store import load_bars

    cols: dict[str, pd.Series] = {}
    print("book (V3 minus RSI(2)) ...", flush=True)
    cols["book"] = _book(V3, DROP)
    print("book_live (settings.yaml) ...", flush=True)
    cols["book_live"] = _book(None, None)
    print("ORB + QQQ noise ...", flush=True)
    cols["orb"], cols["qqq_noise"] = _intraday()
    print("winners momentum ...", flush=True)
    cols["winners"] = _winners()
    closes = load_bars(list(ETFS) + ["^IRX"])["close"]
    for t in ETFS:
        cols[t] = closes[t].pct_change()
    cols["rf"] = closes["^IRX"].shift(1) / 100 / 252
    out = pd.DataFrame(cols).loc[BOOK_START:]
    # intraday sleeves are flat (0) on days they don't trade, inside their coverage
    for c in ("orb", "qqq_noise"):
        first = cols[c].index.min()
        out.loc[out.index >= first, c] = out.loc[out.index >= first, c].fillna(0.0)
    return out


def load(rebuild: bool = False) -> pd.DataFrame:
    path = cache_dir() / "streams.parquet"
    if rebuild or not path.exists():
        build().to_parquet(path)
    return pd.read_parquet(path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--rebuild", action="store_true")
    args = p.parse_args()
    s = load(args.rebuild)
    print(s.describe().T.to_string())
    print(s.drop(columns="rf").dropna().corr().round(2).to_string())


if __name__ == "__main__":
    main()
