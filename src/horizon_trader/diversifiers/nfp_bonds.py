"""Treasuries held over jobs-report (Employment Situation) release sessions.

    uv run python -m horizon_trader.diversifiers.nfp_bonds

Pre-registered rules: research/diversifiers/nfp_bonds/protocol.md (dates in nfp_dates.csv).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.config import REPO_ROOT
from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import fomc_bonds as F
from horizon_trader.diversifiers import streams as S

DATES = REPO_ROOT / "research" / "diversifiers" / "nfp_bonds" / "nfp_dates.csv"


def event_mask(sessions: pd.DatetimeIndex, dates, before: int = 0, shift_days: int = 0):
    """True on sessions t-before .. t for each release t (optionally shifted by calendar days)."""
    m = np.zeros(len(sessions), dtype=bool)
    for d in pd.DatetimeIndex(dates) + pd.Timedelta(days=shift_days):
        i = sessions.searchsorted(d)
        if i < len(sessions) and (shift_days or sessions[i] == d):
            m[max(i - before, 0) : i + 1] = True
    return pd.Series(m, index=sessions)


def main() -> None:
    st = S.load()
    rf = st["rf"]
    dates = pd.read_csv(DATES, parse_dates=["date"])["date"]
    px = load_bars(["IEF", "TLT"])["close"]
    for t, before, primary in (("IEF", 0, True), ("IEF", 1, False), ("TLT", 0, False)):
        c = px[t].dropna().loc["2007-12":]
        mask = event_mask(c.index, dates, before)
        r = F.run(c, mask, 0.0002).loc["2008":]
        held = mask.reindex(r.index).fillna(False).astype(float)
        ret = c.pct_change().dropna()
        ev = ret[event_mask(c.index, dates, 0).reindex(ret.index).fillna(False)]
        pl = ret[event_mask(c.index, dates, 0, shift_days=7).reindex(ret.index).fillna(False)]
        label = f"{t} sessions t-{before}..t" if before else f"{t} release session"
        print(f"== {label} ==")
        for a, b in (("2008", "2016"), ("2017", "2026")):
            x, p = ev.loc[a:b], pl.loc[a:b]
            tv = x.mean() / x.std() * len(x) ** 0.5
            print(
                f"  {a}-{b}: release-day mean {x.mean() * 1e4:+.1f} bps (t {tv:.2f}, "
                f"n {len(x)}) vs placebo {p.mean() * 1e4:+.1f} bps"
            )
        if primary:
            v = E.evaluate(r, st, "IEF jobs day", exposure=held)
            print(E.report(v, "N1 IEF on jobs-report days (primary)"))
            pd.DataFrame([{**v.checks, "verdict": v.status}]).to_csv(
                S.cache_dir() / "nfp_bonds.csv"
            )
        else:
            s = E.stats(r, rf, exposure=held)
            print(f"  sleeve Sharpe (financing-aware) {s['Sharpe']:.2f}, t {s['t']:.2f}")


if __name__ == "__main__":
    main()
