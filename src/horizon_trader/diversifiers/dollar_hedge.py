"""Hedge the book's (negative) dollar beta with UUP; pre-registered in
research/diversifiers/dollar_hedge/protocol.md.

    uv run python -m horizon_trader.diversifiers.dollar_hedge
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends

WINDOW = 126
SLIP = 0.0005
BOOK_GROSS = 0.9
SPREAD = 0.015


def hedge_ratio(book: pd.Series, uup: pd.Series, window: int = WINDOW) -> pd.Series:
    """Month-end h = clip(-beta(book on UUP, trailing window), 0, 1); row t uses data <= t."""
    df = pd.concat([book, uup], axis=1, keys=["b", "u"], sort=True).dropna()
    beta = df["b"].rolling(window).cov(df["u"]) / df["u"].rolling(window).var()
    ends = month_ends(df.index)
    return (-beta).clip(0, 1).loc[ends].dropna(), beta.loc[ends].dropna()


def hedged(book: pd.Series, uup: pd.Series, rf: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Daily hedged returns; h decided at a month-end close is held from the next session (the
    open-vs-close difference on the trade day is ignored: UUP moves ~0.3%/day)."""
    h_m, beta = hedge_ratio(book, uup)
    h = h_m.reindex(book.index).ffill().shift(1).fillna(0.0)
    trade = h.diff().abs().fillna(h)
    borrowed = (BOOK_GROSS + h - 1).clip(lower=0)
    rate = rf.reindex(book.index).ffill().fillna(0.0) + SPREAD / 252
    r = book + h * uup.reindex(book.index).fillna(0.0) - trade * SLIP - borrowed * rate
    first = h_m.index[0]
    return r.loc[first:], h.loc[first:]


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    uup = load_bars(["UUP"])["close"]["UUP"].pct_change()
    rows, yearly = [], {}
    for name in ("book", "book_live"):
        b = streams[name].dropna()
        r, h = hedged(b, uup, rf)
        base = b.loc[r.index]
        _, beta = hedge_ratio(b, uup)
        h1, h2 = E.halves(r.index)
        s = {k: E.stats(x, rf) for k, x in {"hedged": r, "unhedged": base}.items()}
        rows.append(
            {
                "book": name,
                "from": r.index[0].date(),
                "Sharpe unhedged": s["unhedged"]["Sharpe"],
                "Sharpe hedged": s["hedged"]["Sharpe"],
                "h1 un/hedged": f"{E.stats(base.loc[h1], rf)['Sharpe']:.2f}/"
                f"{E.stats(r.loc[h1], rf)['Sharpe']:.2f}",
                "h2 un/hedged": f"{E.stats(base.loc[h2], rf)['Sharpe']:.2f}/"
                f"{E.stats(r.loc[h2], rf)['Sharpe']:.2f}",
                "CAGR un/hedged": f"{s['unhedged']['CAGR']:.1%}/{s['hedged']['CAGR']:.1%}",
                "vol un/hedged": f"{s['unhedged']['vol']:.1%}/{s['hedged']['vol']:.1%}",
                "maxDD un/hedged": f"{s['unhedged']['max_DD']:.1%}/{s['hedged']['max_DD']:.1%}",
                "beta<0 share": (beta < 0).mean(),
                "mean h": h.mean(),
                "pass1": E.stats(r.loc[h1], rf)["Sharpe"] > E.stats(base.loc[h1], rf)["Sharpe"]
                and E.stats(r.loc[h2], rf)["Sharpe"] > E.stats(base.loc[h2], rf)["Sharpe"],
                "pass2": s["hedged"]["max_DD"] >= s["unhedged"]["max_DD"] - 0.02,
                "pass3": (beta < 0).mean() >= 0.75,
            }
        )
        yearly[f"{name} h"] = h.groupby(h.index.year).mean()
        yearly[f"{name} hedged-unhedged"] = (1 + r).groupby(r.index.year).prod() - (
            1 + base
        ).groupby(base.index.year).prod()
        if name == "book":
            stack = (streams["book"] + streams["orb"] + streams["qqq_noise"]).dropna()
            st_h = (stack + (r - base).reindex(stack.index)).dropna()
            print(
                f"2021+ stack Sharpe {E.stats(stack, rf)['Sharpe']:.2f} -> "
                f"{E.stats(st_h, rf)['Sharpe']:.2f} with the dollar hedge"
            )
    table = pd.DataFrame(rows).set_index("book")
    yearly["UUP"] = (1 + uup.dropna()).groupby(uup.dropna().index.year).prod() - 1
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(table.to_string())
        print(pd.DataFrame(yearly).loc[2008:].round(3).to_string())
    table.to_csv(S.cache_dir() / "dollar_hedge.csv")
    pd.DataFrame(yearly).to_csv(S.cache_dir() / "dollar_hedge_yearly.csv")


if __name__ == "__main__":
    main()
