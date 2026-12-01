"""Earnings announcement premium among the 200 largest US stocks, SPY-hedged.

    uv run python -m horizon_trader.diversifiers.earnings_premium

Pre-registered rules: research/diversifiers/earnings_premium/protocol.md. Actual event sessions
come from SEC 8-K Item 2.02 filings; the tradable strategy uses the PREDICTED session = the
session 364 days after an actual event 330-400 days earlier (Frazzini-Lamont), known a year
ahead. E1: hold from the close of P-5 to the close of P+1, short SPY against it. E2: monthly
long expected announcers / short the rest.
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
from horizon_trader.execution import costs

PRE, POST = 4, 1  # returns of sessions P-4 .. P+1
SLIP_STOCK, SLIP_SPY = 0.0002, 0.0001
BORROW = 0.01


def event_dates(cik: str) -> list[pd.Timestamp]:
    """Calendar date of each 8-K Item 2.02 filing, moved to the next day when accepted at or
    after 16:00 New York time (the market reacts the next session)."""
    p = sec.sec_dir() / "submissions" / f"CIK{str(int(cik)).zfill(10)}.json.gz"
    if not p.exists():
        return []
    with gzip.open(p, "rt", encoding="utf-8") as f:
        r = json.load(f)["filings"]["recent"]
    out = []
    for form, items, acc in zip(r["form"], r["items"], r["acceptanceDateTime"], strict=True):
        if form not in ("8-K", "8-K/A") or "2.02" not in (items or ""):
            continue
        ts = pd.Timestamp(acc).tz_convert("America/New_York")
        day = ts.normalize().tz_localize(None)
        if ts.hour >= 16:
            day += pd.Timedelta(days=1)
        out.append(day)
    return sorted(set(out))


def to_session(dates, sessions: pd.DatetimeIndex) -> np.ndarray:
    """Index of the first session on or after each date (len(sessions) if beyond the end)."""
    return sessions.searchsorted(pd.DatetimeIndex(dates), side="left")


def predicted_sessions(actual: list[pd.Timestamp], sessions: pd.DatetimeIndex) -> np.ndarray:
    """Predicted event sessions: actual event date + 364 days. Each prediction is known on the
    actual event date, a year before it is used."""
    pred = [d + pd.Timedelta(days=364) for d in actual]
    pos = to_session(pred, sessions)
    return pos[pos < len(sessions)]


def holdings(
    event_pos: dict[str, np.ndarray], sessions: pd.DatetimeIndex, mask: pd.DataFrame
) -> pd.DataFrame:
    """Boolean session x ticker: True on return days P-PRE..P+POST of each event P, when the
    stock is in the universe at the entry close (P-PRE-1)."""
    held = pd.DataFrame(False, index=sessions, columns=mask.columns)
    for t, ps in event_pos.items():
        if t not in held.columns:
            continue
        col = held.columns.get_loc(t)
        for p in ps:
            entry = p - PRE - 1
            if entry < 0 or p + POST >= len(sessions) or not mask.iat[entry, col]:
                continue
            held.iloc[p - PRE : p + POST + 1, col] = True
    return held


def daily_book(
    held: pd.DataFrame,
    rets: pd.DataFrame,
    spy: pd.Series,
    slip_stock: float,
    slip_spy: float,
    with_costs: bool = True,
) -> pd.Series:
    """Equal weight across held names, 1x, short SPY at the same notional; daily rebalanced."""
    n = held.sum(axis=1)
    w = held.div(n.replace(0, np.nan), axis=0).fillna(0.0)
    long = (w * rets.fillna(0.0)).sum(axis=1)
    on = (n > 0).astype(float)
    gross = long - on * spy.reindex(held.index).fillna(0.0)
    if not with_costs:
        return gross
    # trades at the close of the day before: change in weights (drift ignored, approximation)
    dw = w.diff().abs().sum(axis=1).fillna(w.abs().sum(axis=1))
    dspy = on.diff().abs().fillna(on)
    c = dw.shift(-1).fillna(0) * (slip_stock + 0.5 * costs.SEC_FEE) + dspy.shift(-1).fillna(0) * (
        slip_spy + 0.5 * costs.SEC_FEE
    )
    fin = on * BORROW / 252
    return gross - c - fin


def main() -> None:
    streams = S.load()
    rf = streams["rf"]
    print("loading point-in-time panels ...", flush=True)
    data = M.pit_data()
    c = data["adj"]
    cols = [t for t in data["stock_cols"] if t in c.columns]
    sessions = c.index
    rets = c[cols].pct_change(fill_method=None)
    spy = c["SPY"].pct_change()
    mask = universe_mask(sessions, cols, data["caps"])
    caps = data["caps"]
    cik_of = caps.sort_values("date").groupby("ticker")["cik"].last().dropna()
    cik_of = cik_of[cik_of.astype(str).str.strip().str.isdigit()]
    in_uni = mask.any()
    tickers = [t for t in cik_of.index if t in in_uni.index and in_uni[t]]

    actual_pos, pred_pos, hit, n_pred = {}, {}, 0, 0
    for t in tickers:
        ev = event_dates(cik_of[t])
        if not ev:
            continue
        a = to_session(ev, sessions)
        actual_pos[t] = a[(a > 0) & (a < len(sessions))]
        pp = predicted_sessions(ev, sessions)
        pred_pos[t] = pp[pp > PRE + 1]
        # accuracy: actual event within the predicted window (P-PRE .. P+POST)
        for p in pred_pos[t]:
            n_pred += 1
            if np.any((actual_pos[t] >= p - PRE) & (actual_pos[t] <= p + POST)):
                hit += 1
    print(
        f"{len(actual_pos)} tickers with 8-K 2.02 events; predicted windows containing the "
        f"actual event: {hit}/{n_pred} = {hit / max(n_pred, 1):.0%}",
        flush=True,
    )

    held_pred = holdings(pred_pos, sessions, mask)
    held_act = holdings(actual_pos, sessions, mask)
    e1 = daily_book(held_pred, rets, spy, SLIP_STOCK, SLIP_SPY)
    e1_g = daily_book(held_pred, rets, spy, 0, 0, with_costs=False)
    e1_0 = daily_book(held_pred, rets, spy, 0, 0)
    e1_5 = daily_book(held_pred, rets, spy, 0.0005, 0.0005)
    hind = daily_book(held_act, rets, spy, SLIP_STOCK, SLIP_SPY)
    first = sessions[sessions.searchsorted(pd.Timestamp("2021-12-15"))]
    e1, e1_g, e1_0, e1_5, hind = (x.loc[first:] for x in (e1, e1_g, e1_0, e1_5, hind))

    # E2 monthly: long names with a predicted event next month, short the rest of the universe
    ends = month_ends(sessions)[:-1]
    rows_w = {}
    for d in ends:
        if d < first:
            continue
        nxt = sessions[(sessions > d)]
        if nxt.empty:
            continue
        m_end = nxt[nxt.to_period("M") == nxt[0].to_period("M")][-1]
        lo, hi = sessions.get_loc(nxt[0]), sessions.get_loc(m_end)
        uni = mask.loc[d]
        uni = uni[uni].index
        ann = {t for t, ps in pred_pos.items() if np.any((ps >= lo) & (ps <= hi))}
        longs = [t for t in uni if t in ann]
        shorts = [t for t in uni if t not in ann]
        if len(longs) < 10 or len(shorts) < 10:
            continue
        w = pd.Series(0.0, index=list(uni))
        w[longs] = 1.0 / len(longs)
        w[shorts] = -1.0 / len(shorts)
        rows_w[d] = w
    tw = pd.DataFrame(rows_w).T.fillna(0.0)
    e2, _ = run_weights(tw, data["adj_open"][tw.columns], c[tw.columns], SLIP_STOCK, BORROW)

    n_held = held_pred.loc[first:].sum(axis=1)
    win = []
    for t, ps in pred_pos.items():
        for p in ps:
            if p - PRE - 1 < sessions.get_loc(first) or p + POST >= len(sessions):
                continue
            r = (1 + rets[t].iloc[p - PRE : p + POST + 1].fillna(0)).prod() - 1
            m = (1 + spy.iloc[p - PRE : p + POST + 1].fillna(0)).prod() - 1
            if mask[t].iloc[p - PRE - 1]:
                win.append(r - m)
    win = pd.Series(win)
    print(
        f"predicted windows traded: {len(win)}, mean SPY-adjusted return {win.mean():.2%} "
        f"(t {win.mean() / win.std() * np.sqrt(len(win)):.2f}), median {win.median():.2%}; "
        f"names held: mean {n_held.mean():.1f}, days with none {(n_held == 0).mean():.0%}"
    )

    rows = []
    for name, r in {
        "E1 daily window (primary)": e1,
        "E2 monthly Frazzini-Lamont": e2,
        "hindsight: actual 8-K dates (not tradable)": hind,
    }.items():
        v = E.evaluate(r, streams, name.split()[0])
        print(E.report(v, name), "\n")
        ch = v.checks
        rows.append(
            {
                "strategy": name,
                **{k: v.table.iloc[0][k] for k in ("CAGR", "Sharpe", "t", "vol", "max_DD")},
                "Sharpe h1": ch["sharpe_h1"],
                "Sharpe h2": ch["sharpe_h2"],
                "corr book d": ch["corr_book_daily"],
                "corr book w": ch["corr_book_weekly"],
                "tail beta": ch["tail_beta_book"],
                "corr SPY": v.corr.get("SPY"),
                "book h1/h2": "{:.2f}/{:.2f}".format(*ch["book_sharpe_h1_h2"]),
                "+cand h1/h2": "{:.2f}/{:.2f}".format(*ch["combo_sharpe_h1_h2"]),
                "stack": ch.get("stack_sharpe"),
                "stack+": ch.get("stack_plus_sharpe"),
                "verdict": v.status if name.startswith("E1") else "reported",
            }
        )
    rows[0] |= {
        "gross Sharpe": E.stats(e1_g, rf)["Sharpe"],
        "Sharpe @0bp": E.stats(e1_0, rf)["Sharpe"],
        "Sharpe @5bp": E.stats(e1_5, rf)["Sharpe"],
    }
    table = pd.DataFrame(rows).set_index("strategy")
    with pd.option_context("display.width", 260, "display.max_columns", 30):
        print(table.round(3).to_string())
        yrs = pd.DataFrame(
            {
                "E1": (1 + e1).groupby(e1.index.year).prod() - 1,
                "E2": (1 + e2).groupby(e2.index.year).prod() - 1,
                "hindsight": (1 + hind).groupby(hind.index.year).prod() - 1,
            }
        )
        print(yrs.map(lambda x: f"{x:.1%}").to_string())
    table.to_csv(S.cache_dir() / "earnings_premium.csv")
    yrs.to_csv(S.cache_dir() / "earnings_premium_yearly.csv")


if __name__ == "__main__":
    main()
