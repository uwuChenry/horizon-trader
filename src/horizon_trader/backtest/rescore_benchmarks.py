"""Re-score benchmark comparisons that used Sharpe at a 0% rate (research/scoring_audit/).

    uv run python -m horizon_trader.backtest.rescore_benchmarks

1. winners_momentum: the $5k top-10/top-20 (12-1) curves vs SPY, and vs SPY levered to the same
   beta. The study used Sharpe at rf = 0 and levered SPY for free; here the momentum book gets
   cash-aware excess returns and the levered SPY pays T-bill + 1.5% on the borrowed part.
2. Buy-and-hold benchmarks of the intraday studies (ORB, QQQ noise): intraday sleeves are flat
   overnight, so their rf = 0 Sharpe already equals the cash-aware one, but SPY/QQQ were also
   scored at rf = 0, which flatters them.
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.backtest import excess as X
from horizon_trader.backtest import megacap as M
from horizon_trader.backtest import winners as W
from horizon_trader.config import REPO_ROOT
from horizon_trader.datasources.store import load_bars

OUT = REPO_ROOT / "research" / "scoring_audit"
WINDOWS = {
    "ORB study (2021-10 to 2026-05)": ("2021-10-01", "2026-05-31"),
    "noise study, all (2021-10 to 2026-09)": ("2021-10-01", "2026-09-30"),
    "noise study, pre-publication (to 2024-05-14)": ("2021-10-01", "2024-05-14"),
    "noise study, post-publication (2024-05-15+)": ("2024-05-15", "2026-09-30"),
    "book_upgrade overlays (2021-11-15+)": ("2021-11-15", None),
}


def winners(rf: pd.Series) -> pd.DataFrame:
    data = M.pit_data()
    adj = data["adj"]
    rows = []
    lb, sk = W.SIGNALS["12-1"]
    for n in W.SIZES:
        sched = W.schedules(data, lb, sk, n)
        eq, trades = W.net_equity(data, sched)
        r = eq.pct_change().dropna()
        x = X.long_exposure(trades, adj, eq)
        spy = adj["SPY"].pct_change().reindex(r.index)
        beta = r.cov(spy) / spy.var()
        cc = X.credited(r, x, rf)
        for name, raw, cred in (
            (f"momentum 12-1 top {n}, $5k net", r, cc),
            ("SPY (price only)", spy, spy),
            (
                f"SPY levered {beta:.2f}x (same beta as top {n})",
                beta * spy,
                X.credited(beta * spy, pd.Series(beta, index=spy.index), rf),
            ),
        ):
            s = X.stats(cred, rf)
            rows.append(
                {
                    "comparison": f"top {n}",
                    "series": name,
                    "from": r.index[0].date(),
                    "Sharpe rf=0 (as reported)": X.sharpe_rf0(raw),
                    "Sharpe cash-aware": s["Sharpe"],
                    "CAGR cash-aware": s["CAGR"],
                    "max_DD": s["max_DD"],
                    "mean exposure": float(x.mean()) if "momentum" in name else None,
                }
            )
    return pd.DataFrame(rows)


def benchmarks(rf: pd.Series) -> pd.DataFrame:
    px = load_bars(["SPY", "QQQ"])["close"]
    rows = []
    for label, (a, b) in WINDOWS.items():
        for t in ("SPY", "QQQ"):
            r = px[t].pct_change().loc[a:b].dropna()
            s = X.stats(r, rf)
            rows.append(
                {
                    "window": label,
                    "benchmark": t,
                    "CAGR": s["CAGR"],
                    "Sharpe rf=0 (as reported)": X.sharpe_rf0(r),
                    "Sharpe excess (cash-aware)": s["Sharpe"],
                    "mean T-bill %/yr": rf.reindex(r.index).mean() * 252,
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    rf = load_bars(["^IRX"])["close"]["^IRX"].shift(1) / 100 / 252
    OUT.mkdir(parents=True, exist_ok=True)
    b = benchmarks(rf)
    w = winners(rf)
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        print(b.round(3).to_string(index=False))
        print(w.round(3).to_string(index=False))
    b.to_csv(OUT / "benchmarks_intraday.csv", index=False, float_format="%.4f", lineterminator="\n")
    w.to_csv(OUT / "benchmarks_winners.csv", index=False, float_format="%.4f", lineterminator="\n")


if __name__ == "__main__":
    main()
