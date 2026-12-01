"""The Treasury auction cycle (Lou, Yan & Zhang 2013) traded with IEF and TLT.

    uv run python -m horizon_trader.diversifiers.treasury_auctions [--refresh]

Pre-registered rules: research/diversifiers/treasury_auctions/protocol.md. Auction dates from
the U.S. Treasury Fiscal Data API (public, no key), cached in data/research/diversifiers/.
T1: IEF -1 over sessions A-4..A of each nominal 10-year auction and +1 over A+1..A+5; TLT
-0.5/+0.5 around 30-year auctions; trades at closes. T2: post windows only.
"""

from __future__ import annotations

import argparse
import json
import urllib.request

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs

API = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/"
    "auctions_query?fields=auction_date,security_type,original_security_term,reopening,"
    "inflation_index_security,floating_rate&filter=auction_date:gte:2001-01-01,"
    "security_type:in:(Note,Bond)&page%5Bsize%5D=10000&sort=auction_date"
)
PRE, POST = 5, 5  # pre = sessions A-4..A, post = A+1..A+5
LEGS = {"IEF": ("10-Year", 1.0), "TLT": ("30-Year", 0.5)}
SLIP = 0.0002
BORROW = 0.005
PAPER_END = "2008-12-31"
START = "2002-08-01"


def calendar(refresh: bool = False) -> pd.DataFrame:
    path = S.cache_dir() / "treasury_auctions.parquet"
    if refresh or not path.exists():
        req = urllib.request.Request(API, headers={"User-Agent": "horizon-trader research"})
        with urllib.request.urlopen(req, timeout=60) as f:
            df = pd.DataFrame(json.load(f)["data"])
        df["auction_date"] = pd.to_datetime(df["auction_date"])
        df.to_parquet(path)
    return pd.read_parquet(path)


def nominal_dates(cal: pd.DataFrame, term: str) -> pd.DatetimeIndex:
    m = (
        (cal["original_security_term"] == term)
        & (cal["inflation_index_security"] != "Yes")
        & (cal["floating_rate"] != "Yes")
    )
    return pd.DatetimeIndex(sorted(cal.loc[m, "auction_date"].unique()))


def window_positions(
    sessions: pd.DatetimeIndex, auctions: pd.DatetimeIndex, size: float, parts: str = "both"
) -> pd.Series:
    """Position held over each session's return (close t-1 -> close t): -size in pre windows,
    +size in post windows, summed over auctions."""
    pos = np.zeros(len(sessions))
    for a in auctions:
        i = sessions.searchsorted(a)
        if i >= len(sessions) or sessions[i] != a:
            continue  # auction on a non-session day (never expected) or outside the data
        if parts in ("both", "pre"):
            pos[max(i - PRE + 1, 0) : i + 1] -= size
        if parts in ("both", "post"):
            pos[i + 1 : i + POST + 1] += size
    return pd.Series(pos, index=sessions)


def returns(pos: pd.DataFrame, rets: pd.DataFrame, slip: float = SLIP, net: bool = True):
    """Daily return of positions (held over each session's close-to-close return). Changes are
    traded at the previous close; costs are booked on the day the new position starts."""
    gross = (pos * rets).sum(axis=1)
    if not net:
        return gross
    traded = pos.diff().abs().fillna(pos.abs())
    sells = pos.diff().clip(upper=0).abs().fillna(0)
    c = (traded * slip).sum(axis=1) + (sells * costs.SEC_FEE).sum(axis=1)
    fin = pos.clip(upper=0).abs().sum(axis=1) * BORROW / 252
    return gross - c - fin


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--refresh", action="store_true")
    args = p.parse_args()
    streams = S.load()
    rf = streams["rf"]
    cal = calendar(args.refresh)
    closes = load_bars(list(LEGS))["close"][list(LEGS)].dropna()
    last_auction = cal["auction_date"].max()
    closes = closes.loc[START : last_auction + pd.Timedelta(days=10)]
    rets = closes.pct_change().fillna(0.0)
    sessions = closes.index
    auctions = {t: nominal_dates(cal, term) for t, (term, _) in LEGS.items()}

    def book(parts="both", legs=tuple(LEGS)):
        return pd.DataFrame(
            {t: window_positions(sessions, auctions[t], LEGS[t][1], parts) for t in legs}
        )

    variants = {
        "T1 long/short timing (primary)": book(),
        "T2 long/flat, post windows only": book("post"),
        "T1 IEF leg only": book(legs=("IEF",)).reindex(columns=list(LEGS), fill_value=0.0),
        "T1 TLT leg only": book(legs=("TLT",)).reindex(columns=list(LEGS), fill_value=0.0),
    }
    rows = []
    for name, pos in variants.items():
        r = returns(pos, rets).iloc[1:]
        g = returns(pos, rets, net=False).iloc[1:]
        rows.append(
            {
                "variant": name,
                **{k: E.stats(r, rf)[k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "gross ann. 2002-08": g.loc[:PAPER_END].mean() * 252,
                "gross ann. 2009+": g.loc[PAPER_END:].mean() * 252,
                "gross t 2009+": g.loc[PAPER_END:].mean()
                / g.loc[PAPER_END:].std()
                * np.sqrt(len(g.loc[PAPER_END:])),
                "Sharpe @1bp": E.stats(returns(pos, rets, 0.0001).iloc[1:], rf)["Sharpe"],
                "Sharpe @5bp": E.stats(returns(pos, rets, 0.0005).iloc[1:], rf)["Sharpe"],
                "share of days active": (pos.abs().sum(axis=1) > 0).mean(),
            }
        )
        if name.startswith("T1 long/short") or name.startswith("T2"):
            v = E.evaluate(r, streams, name.split()[0])
            print(E.report(v, name), "\n")
            ch = v.checks
            rows[-1] |= {
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "verdict": v.status,
            }
    # event study: mean pre and post window returns per auction
    ev = []
    for t, (_term, _) in LEGS.items():
        for a in auctions[t]:
            i = sessions.searchsorted(a)
            if i >= len(sessions) or sessions[i] != a or i < PRE or i + POST >= len(sessions):
                continue
            pre = (1 + rets[t].iloc[i - PRE + 1 : i + 1]).prod() - 1
            post = (1 + rets[t].iloc[i + 1 : i + POST + 1]).prod() - 1
            ev.append({"etf": t, "date": a, "pre": pre, "post": post})
    ev = pd.DataFrame(ev)
    ev["period"] = np.where(ev["date"] <= PAPER_END, "2002-08", "2009+")
    summ = ev.groupby(["etf", "period"]).agg(
        n=("pre", "size"),
        pre_bps=("pre", lambda x: x.mean() * 1e4),
        post_bps=("post", lambda x: x.mean() * 1e4),
    )
    diff = ev.assign(d=ev["post"] - ev["pre"]).groupby(["etf", "period"])["d"]
    summ["post-pre bps"] = diff.mean() * 1e4
    summ["t"] = diff.mean() / diff.std() * np.sqrt(diff.count())
    table = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 260, "display.max_columns", 30):
        print(table.round(3).to_string())
        print(summ.round(2).to_string())
    table.to_csv(S.cache_dir() / "treasury_auctions.csv")
    summ.to_csv(S.cache_dir() / "treasury_auctions_events.csv")


if __name__ == "__main__":
    main()
