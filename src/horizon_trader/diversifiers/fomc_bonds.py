"""Treasury ETFs held only in 3-session windows around scheduled FOMC announcements.

    uv run python -m horizon_trader.diversifiers.fomc_bonds

Pre-registered rules: research/diversifiers/fomc_bonds/protocol.md (dates in fomc_dates.csv
beside it). Long from the close of t-2 to the close of t+1 (returns of t-1, t, t+1).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.config import REPO_ROOT
from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S
from horizon_trader.execution import costs

DATES = REPO_ROOT / "research" / "diversifiers" / "fomc_bonds" / "fomc_dates.csv"
OOS = "2020-01-01"


def window_mask(sessions: pd.DatetimeIndex, dates) -> pd.Series:
    """True on sessions t-1, t, t+1 of each announcement session t (dates known in advance)."""
    m = np.zeros(len(sessions), dtype=bool)
    for d in pd.DatetimeIndex(dates):
        i = sessions.searchsorted(d)
        if i < len(sessions) and sessions[i] == d:
            m[max(i - 1, 0) : i + 2] = True
    return pd.Series(m, index=sessions)


def run(closes: pd.Series, mask: pd.Series, slip: float) -> pd.Series:
    held = mask.reindex(closes.index).fillna(False).astype(float)
    r = held * closes.pct_change()
    trades = held.diff().abs().fillna(held)  # entries and exits, booked on the day they start
    c = trades.shift(-1).fillna(0) * (slip + 0.5 * costs.SEC_FEE)  # traded at the prior close
    return (r - c).dropna()


def main() -> None:
    st = S.load()
    rf = st["rf"]
    dates = pd.read_csv(DATES, parse_dates=["date"])["date"]
    px = load_bars(["IEF", "TLT"])["close"]
    rows = []
    for t in ("IEF", "TLT"):
        c = px[t].dropna().loc["2002-08":]
        mask = window_mask(c.index, dates)
        r = run(c, mask, 0.0002)
        r5 = run(c, mask, 0.0005)
        bh = c.pct_change().dropna()
        lr_in = np.log1p(bh[mask.reindex(bh.index).fillna(False)]).sum()
        lr_all = np.log1p(bh).sum()
        pre, post = bh.loc[:OOS], bh.loc[OOS:]
        mpre, mpost = mask.reindex(pre.index).fillna(False), mask.reindex(post.index).fillna(False)
        row = {
            "etf": t,
            "days in window/yr": mask.mean() * 252,
            "window log-ret/yr pre-2020": np.log1p(pre[mpre]).sum() / (len(pre) / 252),
            "outside log-ret/yr pre-2020": np.log1p(pre[~mpre]).sum() / (len(pre) / 252),
            "window log-ret/yr 2020+": np.log1p(post[mpost]).sum() / (len(post) / 252),
            "outside log-ret/yr 2020+": np.log1p(post[~mpost]).sum() / (len(post) / 252),
            "share of total log-ret in windows": lr_in / lr_all,
            **{f"sleeve {k}": v for k, v in E.stats(r, rf).items() if k != "n"},
            "sleeve Sharpe pre-2020": E.stats(r.loc[:OOS], rf)["Sharpe"],
            "sleeve Sharpe 2020+": E.stats(r.loc[OOS:], rf)["Sharpe"],
            "Sharpe @5bp": E.stats(r5, rf)["Sharpe"],
            "B&H Sharpe": E.stats(bh, rf)["Sharpe"],
        }
        if t == "IEF":
            v = E.evaluate(r, st, "IEF FOMC window")
            print(E.report(v, "F1 IEF in FOMC windows (primary)"), "\n")
            row |= {
                "corr book": v.checks["corr_book_daily"],
                "tail beta": v.checks["tail_beta_book"],
                "verdict": v.status,
            }
        rows.append(row)
    tab = pd.DataFrame(rows).set_index("etf")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(tab.round(4).T.to_string())
    tab.to_csv(S.cache_dir() / "fomc_bonds.csv")


if __name__ == "__main__":
    main()
