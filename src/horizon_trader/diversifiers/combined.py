"""What the surviving diversifiers do to the combined book (research/diversifiers/README.md).

    uv run python -m horizon_trader.diversifiers.combined

Not a test (nothing here can pass or fail): the book, the intraday overlays (ORB, QQQ noise),
BTC trend at the umbrella's fixed budget (scaled to half the book's vol on 2015-2020) and the
UUP dollar hedge, combined additively as same-account overlays. Also BTC trend with its mean
cut to its 2024-26 level, and the dollar hedge with zero mean P&L (pure variance effect).
Every overlay pays margin interest (T-bill + 1.5%) while it holds; until the 2026-11-24
re-score the BTC leg was added without it. `--cash-aware-book` uses the book with idle cash
in T-bills (backtest.rescore_books) as the base.
"""

from __future__ import annotations

import argparse

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import crypto_trend as C
from horizon_trader.diversifiers import dollar_hedge as D
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import fomc_bonds as F
from horizon_trader.diversifiers import month_end_treasuries as MT
from horizon_trader.diversifiers import streams as S


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cash-aware-book", action="store_true", help="idle cash earns T-bills")
    args = p.parse_args()
    st = S.load()
    out_name = "combined.csv"
    if args.cash_aware_book:
        cc = pd.read_parquet(S.cache_dir() / "book_cash_aware.parquet")["book"]
        st["book"] = cc.reindex(st.index)
        out_name = "combined_cash_aware_book.csv"
    rf = st["rf"]
    margin = rf.reindex(st.index).ffill().fillna(0.0) + 0.015 / 252
    btc = load_bars(["BTC-USD"])["close"]["BTC-USD"].dropna()
    cal_r, cal_h = C.run(btc, C.target_weights(btc), 0.0002, holdings=True)
    trend = C.to_sessions(cal_r, st.index)
    k = E.scale_to(trend.loc[:"2020"], st["book"].loc[:"2020"])
    btc_x = (k * C.held_sessions(cal_h, st.index)).reindex(st.index).fillna(0.0)
    btc_leg = (k * trend).reindex(st.index).fillna(0.0) - btc_x * margin
    recent = trend.loc["2024":]
    haircut = btc_leg - k * (trend.mean() - recent.mean())  # same vol, 2024-26 mean
    uup = load_bars(["UUP"])["close"]["UUP"].pct_change()
    hedged, _ = D.hedged(st["book"].dropna(), uup, rf)
    hedge = (hedged - st["book"].reindex(hedged.index)).reindex(st.index).fillna(0.0)
    hedge0 = hedge - hedge.mean()
    # FOMC window sleeve: 1x equity in IEF for 3 sessions per meeting (Reg T leaves ~1x of room
    # next to a ~0.9x book), margin-financed at T-bill + 1.5% only while held
    ief = load_bars(["IEF"])["close"]["IEF"].dropna()
    dates = pd.read_csv(F.DATES, parse_dates=["date"])["date"]
    mask = F.window_mask(ief.index, dates)
    held = mask.reindex(st.index).fillna(False).astype(float)
    fomc = F.run(ief, mask, 0.0002).reindex(st.index).fillna(0.0)
    fomc = fomc - held * (rf.reindex(st.index).ffill().fillna(0.0) + 0.015 / 252)
    # Treasury calendar sleeve: IEF (1x) in FOMC windows OR the month's last 2 sessions
    cal_mask = mask | MT.month_end_mask(ief.index, 2)
    cal_held = cal_mask.reindex(st.index).fillna(False).astype(float)
    tcal = F.run(ief, cal_mask, 0.0002).reindex(st.index).fillna(0.0)
    tcal = tcal - cal_held * (rf.reindex(st.index).ffill().fillna(0.0) + 0.015 / 252)
    book = st["book"]
    intraday = st["orb"].fillna(0.0) + st["qqq_noise"].fillna(0.0)
    combos = {
        "book": book,
        "book + dollar hedge": book + hedge,
        "book + BTC trend": book + btc_leg,
        "book + BTC trend + dollar hedge": book + btc_leg + hedge,
        "book + BTC trend (2024-26 edge) + hedge (zero edge)": book + haircut + hedge0,
        "book + FOMC IEF window (1x, margin)": book + fomc,
        "book + FOMC window + dollar hedge": book + fomc + hedge,
        "book + FOMC window + dollar hedge + BTC trend": book + fomc + hedge + btc_leg,
        "book + Treasury calendar (FOMC or month-end)": book + tcal,
        "book + Treasury calendar + dollar hedge": book + tcal + hedge,
        "stack: book + ORB + QQQ noise": book + intraday,
        "stack + BTC trend + dollar hedge": book + intraday + btc_leg + hedge,
        "stack + BTC (2024-26 edge) + hedge (zero edge)": book + intraday + haircut + hedge0,
        "stack + FOMC window + dollar hedge": book + intraday + fomc + hedge,
        "stack + Treasury calendar + dollar hedge": book + intraday + tcal + hedge,
    }
    rows = []
    periods = (
        ("2008-08 to 2026-11", "2008-08-01"),
        ("2015-04 to 2026-11", "2015-04-06"),
        ("2021-11 to 2026-11", "2021-11-15"),
    )
    for period, start in periods:
        for name, r in combos.items():
            if name.startswith("stack") and start < "2021":
                continue
            if "BTC" in name and start < "2015":
                continue
            x = r.loc[start:].dropna()
            s = E.stats(x, rf)
            h1, h2 = E.halves(x.index)
            rows.append(
                {
                    "period": period,
                    "portfolio": name,
                    "CAGR": s["CAGR"],
                    "Sharpe": s["Sharpe"],
                    "vol": s["vol"],
                    "max_DD": s["max_DD"],
                    "Sharpe h1": E.stats(x.loc[h1], rf)["Sharpe"],
                    "Sharpe h2": E.stats(x.loc[h2], rf)["Sharpe"],
                }
            )
    t = pd.DataFrame(rows)
    print(
        f"BTC trend scale k = {k:.2f} (share of capital in BTC on average: "
        f"{k * C.target_weights(btc).loc['2015':].mean():.1%})"
    )
    with pd.option_context("display.width", 200):
        print(t.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    t.to_csv(S.cache_dir() / out_name, index=False)


if __name__ == "__main__":
    main()
