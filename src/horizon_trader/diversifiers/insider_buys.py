"""Insider open-market purchases (SEC Form 4 code P), SPY-hedged event book.

    uv run python -m horizon_trader.diversifiers.insider_buys

Pre-registered rules: research/diversifiers/insider_buys/protocol.md. Data: SEC Insider
Transactions Data Sets (quarterly zips in data/sec/form345/). I1 = cluster buys (>= 2 distinct
owners buying within 30 days, first in 90 days); I2 = officer/director purchase >= $100k.
Entry at the open of the 2nd session after the filing date, held 21 sessions, SPY-hedged.
Deviation from the protocol: Form 4/A amendments are dropped (they can't be linked to their
originals in these tables; most duplicate an original).
"""

from __future__ import annotations

import zipfile

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.config import data_dir
from horizon_trader.datasources import massive_ref
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers.sim import month_ends
from horizon_trader.diversifiers.tug_of_war import universe_mask
from horizon_trader.execution import costs

HOLD = 21
TOP_LIQUID = 500
SLIP_STOCK, SLIP_SPY, BORROW = 0.0003, 0.0001, 0.005


def load_purchases() -> pd.DataFrame:
    """One row per (accession, owner): filing date, issuer symbol/CIK, owner CIK, relationship,
    purchase value (sum of code-P shares x price in the filing)."""
    out = []
    for z in sorted((data_dir() / "sec" / "form345").glob("*_form345.zip")):
        with zipfile.ZipFile(z) as f:
            sub = pd.read_csv(
                f.open("SUBMISSION.tsv"),
                sep="\t",
                dtype=str,
                usecols=[
                    "ACCESSION_NUMBER",
                    "FILING_DATE",
                    "DOCUMENT_TYPE",
                    "ISSUERCIK",
                    "ISSUERTRADINGSYMBOL",
                ],
            )
            own = pd.read_csv(
                f.open("REPORTINGOWNER.tsv"),
                sep="\t",
                dtype=str,
                usecols=["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"],
            )
            tr = pd.read_csv(
                f.open("NONDERIV_TRANS.tsv"),
                sep="\t",
                dtype=str,
                usecols=[
                    "ACCESSION_NUMBER",
                    "TRANS_CODE",
                    "TRANS_SHARES",
                    "TRANS_PRICEPERSHARE",
                    "TRANS_ACQUIRED_DISP_CD",
                ],
            )
        sub = sub[sub["DOCUMENT_TYPE"] == "4"]
        tr = tr[(tr["TRANS_CODE"] == "P") & (tr["TRANS_ACQUIRED_DISP_CD"] == "A")]
        tr = tr.assign(
            value=pd.to_numeric(tr["TRANS_SHARES"], errors="coerce")
            * pd.to_numeric(tr["TRANS_PRICEPERSHARE"], errors="coerce")
        )
        val = tr.groupby("ACCESSION_NUMBER")["value"].sum()
        own = own.groupby("ACCESSION_NUMBER").agg(
            owner=("RPTOWNERCIK", "first"), rel=("RPTOWNER_RELATIONSHIP", "first")
        )
        df = sub.set_index("ACCESSION_NUMBER").join(val, how="inner").join(own, how="left")
        out.append(df.reset_index())
    p = pd.concat(out, ignore_index=True).drop_duplicates("ACCESSION_NUMBER")
    p["date"] = pd.to_datetime(p["FILING_DATE"], format="mixed", dayfirst=False, errors="coerce")
    p["symbol"] = p["ISSUERTRADINGSYMBOL"].str.upper().str.strip()
    return p.dropna(subset=["date", "symbol"])


def cluster_events(p: pd.DataFrame, window: int = 30, gap: int = 90) -> pd.DataFrame:
    """Filing dates when >= 2 distinct owners bought within `window` days (first in `gap`)."""
    ev = []
    for sym, g in p.sort_values("date").groupby("symbol"):
        last = None
        for d in g["date"].unique():
            recent = g[(g["date"] > d - pd.Timedelta(days=window)) & (g["date"] <= d)]
            if recent["owner"].nunique() >= 2 and (
                last is None or d - last > pd.Timedelta(days=gap)
            ):
                ev.append((sym, d))
                last = d
    return pd.DataFrame(ev, columns=["symbol", "date"])


def large_buy_events(p: pd.DataFrame, min_value: float = 100_000, gap: int = 30) -> pd.DataFrame:
    rel = p["rel"].fillna("")
    insider = rel.str.contains("Director") | rel.str.contains("Officer")
    big = p[insider & (p["value"] >= min_value)].sort_values("date")
    ev = []
    for sym, g in big.groupby("symbol"):
        last = None
        for d in g["date"].unique():
            if last is None or d - last > pd.Timedelta(days=gap):
                ev.append((sym, d))
                last = d
    return pd.DataFrame(ev, columns=["symbol", "date"])


def liquid_mask(dollar_vol: pd.DataFrame, cols, n: int = TOP_LIQUID) -> pd.DataFrame:
    dv = dollar_vol[cols]
    mask = pd.DataFrame(False, index=dv.index, columns=cols)
    ends = month_ends(dv.index)
    for i, d in enumerate(ends):
        top = dv.loc[d].dropna().nlargest(n).index
        nxt = ends[i + 1] if i + 1 < len(ends) else dv.index[-1] + pd.Timedelta(days=1)
        mask.loc[(dv.index > d) & (dv.index <= nxt), top] = True
    return mask


def event_book(events, data, mask, slip: float = SLIP_STOCK) -> tuple[pd.Series, pd.Series]:
    """Daily SPY-hedged returns of the equal-weight event book and per-event 21-session excess."""
    c, o = data["adj"], data["adj_open"]
    sessions = c.index
    spy_c, spy_o = c["SPY"], o["SPY"]
    held = {}  # session index -> list of (ticker, is_entry_day)
    per_event = []
    for e in events.itertuples():
        if e.symbol not in mask.columns:
            continue
        i = sessions.searchsorted(e.date, side="right") + 1  # 2nd session after filing
        if i + HOLD - 1 >= len(sessions) or not mask[e.symbol].iat[i]:
            continue
        if np.isnan(o[e.symbol].iat[i]):
            continue
        for j in range(i, i + HOLD):
            held.setdefault(j, []).append((e.symbol, j == i))
        r = c[e.symbol].iat[i + HOLD - 1] / o[e.symbol].iat[i] - 1
        m = spy_c.iat[i + HOLD - 1] / spy_o.iat[i] - 1
        per_event.append(r - m)
    out = np.zeros(len(sessions))
    prev = set()
    for j in range(1, len(sessions)):
        names = held.get(j, [])
        if not names:
            prev = set()
            continue
        x = []
        for t, entry in names:
            if entry:
                r = c[t].iat[j] / o[t].iat[j] - 1
                m = spy_c.iat[j] / spy_o.iat[j] - 1
            else:
                r = c[t].iat[j] / c[t].iat[j - 1] - 1
                m = spy_c.iat[j] / spy_c.iat[j - 1] - 1
            x.append(0.0 if np.isnan(r) else r - m)
        cur = {t for t, _ in names}
        churn = (len(cur - prev) + len(prev - cur)) / max(len(cur), 1)
        cost = churn * (slip + SLIP_SPY + costs.SEC_FEE)
        out[j] = float(np.mean(x)) - cost - BORROW / 252
        prev = cur
    r = pd.Series(out, index=sessions)
    first = min(held) if held else len(sessions) - 1
    return r.iloc[first:], pd.Series(per_event, dtype=float)


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    p = load_purchases()
    print(
        f"{len(p):,} Form 4 purchase filings, {p['date'].min().date()} to {p['date'].max().date()}"
    )
    data = M.pit_data()
    common = massive_ref.load_common_tickers()
    cols = [t for t in data["stock_cols"] if t in data["adj"].columns and t in common]
    liq = liquid_mask(data["dollar_vol"], cols)
    top200 = universe_mask(data["adj"].index, cols, data["caps"])
    p = p[p["symbol"].isin(cols)]
    variants = {
        "I1 cluster buys (primary)": (cluster_events(p), liq),
        "I2 officer/director >= $100k": (large_buy_events(p), liq),
        "I1 cluster buys, top 200 only": (cluster_events(p), top200),
    }
    rows = []
    for name, (ev, mask) in variants.items():
        r, per = event_book(ev, data, mask)
        r1, _ = event_book(ev, data, mask, 0.0001)
        r10, _ = event_book(ev, data, mask, 0.001)
        held = (r != 0).mean()
        v = E.evaluate(r, streams, name.split()[0])
        print(E.report(v, name), "\n")
        ch = v.checks
        rows.append(
            {
                "variant": name,
                "events traded": len(per),
                "mean 21d excess": per.mean(),
                "t events": per.mean() / per.std() * len(per) ** 0.5,
                "median": per.median(),
                "share of days invested": held,
                **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "Sharpe h1": ch["sharpe_h1"],
                "Sharpe h2": ch["sharpe_h2"],
                "Sharpe @1bp": E.stats(r1, rf)["Sharpe"],
                "Sharpe @10bp": E.stats(r10, rf)["Sharpe"],
                "corr book": ch["corr_book_daily"],
                "tail beta": ch["tail_beta_book"],
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "verdict": v.status if "primary" in name else "reported",
            }
        )
    table = pd.DataFrame(rows).set_index("variant")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(table.round(4).to_string())
    table.to_csv(S.cache_dir() / "insider_buys.csv")


if __name__ == "__main__":
    main()
