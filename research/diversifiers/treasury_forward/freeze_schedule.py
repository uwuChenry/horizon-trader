"""Freeze the forward test's windows and placebo windows (run once, 2026-11-24).

    uv run python research/diversifiers/treasury_forward/freeze_schedule.py

Writes schedule_frozen.csv: one row per window (month-end M, FOMC F) from the first entry on
2026-11-25 through the 2027-11-30 checkpoint, each with its placebo window. Entry and exit are
closes; the window earns the returns of the sessions in between.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from horizon_trader.diversifiers import treasury_calendar as TC

OUT = Path(__file__).with_name("schedule_frozen.csv")
FIRST, LAST = pd.Timestamp("2026-11-25"), pd.Timestamp("2027-11-30")


def main() -> None:
    s = TC.sessions(date(2026, 10, 1), date(2028, 1, 31))
    rows = []
    month = s.to_period("M")
    left = pd.Series(1, index=s).groupby(month).cumcount(ascending=False)
    for m in sorted(set(month)):
        days = left[month == m]
        held = days[days < 2].index  # the month's last 2 sessions
        plac = days[(days >= 10) & (days < 12)].index  # same window 10 sessions earlier
        if len(held) < 2 or len(plac) < 2:
            continue
        i, k = s.get_loc(held[0]), s.get_loc(plac[0])
        rows.append(("M", None, s[i - 1], held[-1], s[k - 1], plac[-1]))
    f = TC.fomc_dates()
    for t, status in zip(f["date"], f["status"], strict=True):
        if t < FIRST or t > LAST + pd.Timedelta(days=30):
            continue
        i = s.get_loc(t)
        p = s[s.searchsorted(t + pd.Timedelta(days=14))]  # placebo: two weeks later
        j = s.get_loc(p)
        rows.append(("F", f"{t.date()} ({status})", s[i - 2], s[i + 1], s[j - 2], s[j + 1]))
    cols = ["window", "fomc_date", "buy_close", "sell_close", "placebo_buy_close",
            "placebo_sell_close"]  # fmt: skip
    df = pd.DataFrame(rows, columns=cols)
    df = df[(df["buy_close"] >= FIRST) & (df["sell_close"] <= LAST)]
    df = df.sort_values(["buy_close", "window"]).reset_index(drop=True)
    for c in cols[2:]:
        df[c] = df[c].dt.date
    df.to_csv(OUT, index=False, lineterminator="\n")
    print(df.to_string(index=False))
    print(f"{(df['window'] == 'M').sum()} month-end and {(df['window'] == 'F').sum()} FOMC windows")


if __name__ == "__main__":
    main()
