"""Pre-refunding-announcement sessions (diversifiers/refunding_bonds.py)."""

from __future__ import annotations

import pandas as pd

from horizon_trader.diversifiers import refunding_bonds as RB


def test_pre_session_is_the_last_session_before_the_release():
    s = pd.bdate_range("2026-07-27", "2026-08-07")
    # Monday release: P is the Friday before; a release on a holiday still maps to the prior session
    p = RB.pre_sessions(s, pd.to_datetime(["2026-08-03", "2026-08-06"]))
    assert list(p[p].index.strftime("%Y-%m-%d")) == ["2026-07-31", "2026-08-05"]
    assert not RB.pre_sessions(s, pd.to_datetime(["2026-07-27"])).any()  # no prior session
    assert not RB.pre_sessions(s, pd.to_datetime(["2026-09-01"])).any()  # past the data end
    tail = RB.pre_sessions(s, pd.to_datetime(["2026-08-10"]))  # next Monday: P = last session
    assert tail.iloc[-1] and tail.sum() == 1


def test_placebo_is_ten_sessions_earlier_and_skips_excluded_days():
    s = pd.bdate_range("2026-01-01", periods=40)
    mask = pd.Series(False, index=s)
    mask.iloc[[20, 30]] = True
    exclude = pd.Series(False, index=s)
    exclude.iloc[20] = True  # session 30's placebo (20) is itself excluded
    plac = RB.placebo_sessions(mask, exclude)
    assert list(plac[plac].index) == [s[10]]


def test_scraped_dates_are_monday_estimates_two_days_before_the_statement():
    d = pd.read_csv(RB.HERE / "refunding_dates.csv")
    est = pd.to_datetime(d["estimates_time"].dropna().str[:10])
    assert len(est) >= 95 and est.is_monotonic_increasing
    stmt = pd.to_datetime(d["statement_time"].dropna().str[:10])
    gap = (stmt.reindex(est.index) - est).dt.days.dropna()
    assert (gap.between(0, 3)).mean() > 0.9
