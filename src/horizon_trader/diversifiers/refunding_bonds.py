"""Treasury ETFs on the session before each Treasury refunding announcement (Wang & Zhao 2024).

    uv run python -m horizon_trader.diversifiers.refunding_bonds

Pre-registered rules: research/diversifiers/refunding_bonds/protocol.md.
- E = the release date of the quarterly borrowing estimates, from Treasury's press releases
  (refunding_dates.csv beside the protocol, written by scrape_dates.py).
- P = the last NYSE session before E. A P-sleeve buys at the close before P and sells at the
  close of P.
- The primary test uses only the P sessions the Treasury calendar sleeve (month-end + FOMC)
  doesn't already hold.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.config import REPO_ROOT
from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import fomc_bonds as FB
from horizon_trader.diversifiers import month_end_treasuries as ME
from horizon_trader.diversifiers import streams as S

HERE = REPO_ROOT / "research" / "diversifiers" / "refunding_bonds"
OOS = "2024-01-01"  # the paper's sample ends in Q4 2023
IS_HALVES = (("2002-08-01", "2012-12-31"), ("2013-01-01", "2023-12-31"))
SLEEVE_HALVES = (("2008-01-01", "2016-12-31"), ("2017-01-01", "2026-12-31"))
PLACEBO_LAG = 10  # sessions earlier


def event_dates() -> pd.DatetimeIndex:
    d = pd.read_csv(HERE / "refunding_dates.csv")
    return pd.DatetimeIndex(pd.to_datetime(d["estimates_time"].dropna().str[:10])).sort_values()


def pre_sessions(sessions: pd.DatetimeIndex, events) -> pd.Series:
    """True on the last session strictly before each event date."""
    m = np.zeros(len(sessions), dtype=bool)
    for e in pd.DatetimeIndex(events):
        i = sessions.searchsorted(e)  # first session on or after E
        if i == 0 or (i == len(sessions) and e > sessions[-1] + pd.Timedelta(days=4)):
            continue  # before the data, or too far past its end to know P
        m[i - 1] = True
    return pd.Series(m, index=sessions)


def calendar_mask(sessions: pd.DatetimeIndex) -> pd.Series:
    """Sessions the Treasury calendar sleeve holds: the month's last 2, or FOMC t-1..t+1."""
    fomc = pd.read_csv(FB.DATES, parse_dates=["date"])["date"]
    return ME.month_end_mask(sessions, 2) | FB.window_mask(sessions, fomc)


def placebo_sessions(mask: pd.Series, exclude: pd.Series, lag: int = PLACEBO_LAG) -> pd.Series:
    out = np.zeros(len(mask), dtype=bool)
    for i in np.flatnonzero(mask.to_numpy()):
        j = i - lag
        if j >= 0 and not exclude.iat[j]:
            out[j] = True
    return pd.Series(out, index=mask.index)


def tstat(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / x.std() * np.sqrt(len(x))) if len(x) > 1 else float("nan")


def describe(r: pd.Series) -> dict:
    return {"n": len(r), "mean bps": r.mean() * 1e4, "t": tstat(r), "hit": (r > 0).mean()}


def main() -> None:
    st = S.load()
    rf = st["rf"]
    events = event_dates()
    px = load_bars(["IEF", "TLT"])["close"]
    rows, lines = [], []
    for t in ("IEF", "TLT"):
        c = px[t].dropna().loc["2002-08":]
        r = c.pct_change().dropna()
        p = pre_sessions(r.index, events)
        cal = calendar_mask(r.index)
        newp = p & ~cal
        plac = placebo_sessions(newp, cal | p)
        for label, (a, b) in (("in sample 2002-23", ("2002-08", "2023-12")),
                              ("out of sample 2024-26", (OOS, None))):  # fmt: skip
            rr, pp = r.loc[a:b], p.loc[a:b]
            rows.append({"etf": t, "test": "replication: all P", "period": label}
                        | describe(rr[pp]) | {"other days bps": rr[~pp].mean() * 1e4})  # fmt: skip
        periods = (("all", (None, None)), ("2002-12", IS_HALVES[0]), ("2013-23", IS_HALVES[1]),
                   ("2024-26 (OOS)", (OOS, None)))  # fmt: skip
        for label, (a, b) in periods:
            rr = r.loc[a:b]
            rows.append({"etf": t, "test": "primary: new P", "period": label}
                        | describe(rr[newp.loc[a:b]])
                        | {"placebo bps": rr[plac.loc[a:b]].mean() * 1e4,
                           "placebo t": tstat(rr[plac.loc[a:b]])})  # fmt: skip
        overlap = (p & cal).sum()
        lines.append(f"{t}: {int(p.sum())} P sessions, {int(overlap)} already in the calendar "
                     f"({int((p & ME.month_end_mask(r.index, 2)).sum())} month-end), "
                     f"{int(newp.sum())} new")  # fmt: skip
        if t != "IEF":
            continue
        # sleeve effect: Treasury calendar with and without the new P days (1x IEF)
        for name, mask in (("calendar (M+F)", cal), ("calendar + new P", cal | newp),
                           ("P only", p), ("new P only", newp)):  # fmt: skip
            sl = FB.run(c, mask, 0.0002)
            held = mask.reindex(sl.index).fillna(False).astype(float)
            row = {"etf": t, "test": f"sleeve: {name}", "period": "2008-26"}
            s = E.stats(sl.loc["2008":], rf, exposure=held)
            row |= {"Sharpe": s["Sharpe"], "t": s["t"], "CAGR": s["CAGR"]}
            for i, (a, b) in enumerate(SLEEVE_HALVES, 1):
                row[f"Sharpe h{i}"] = E.stats(sl.loc[a:b], rf, exposure=held)["Sharpe"]
            rows.append(row)
            if name == "P only":
                v = E.evaluate(sl, st, "P sleeve", exposure=held)
                lines.append(E.report(v, "P sleeve, IEF on every pre-TRA session (record)"))
    tab = pd.DataFrame(rows)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(tab.round(3).to_string(index=False))
    print("\n".join(lines))
    tab.to_csv(HERE / "results.csv", index=False, float_format="%.4f", lineterminator="\n")


if __name__ == "__main__":
    main()
