# Protocol: Treasuries held only around FOMC meetings (written 2026-11-24, before running)

**Idea.** [Hillenbrand, "The Fed and the Secular Decline in Interest
Rates"](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3550593): essentially the whole
decline in long-term Treasury yields from 1980 to 2019 happened in 3-day windows around
scheduled FOMC announcements. Yields barely moved, net, the rest of the time. If the window
effect persists, holding Treasuries only around meetings (about 24 sessions a year) earns most
of the bond return with a tenth of the exposure and almost no link to the equity book. **The
paper's sample ends in 2019, so 2020-2026, a rising-rate era, is out of sample.**

**Dates.** Scheduled FOMC announcement dates 2002-2026 (8 a year; unscheduled
inter-meeting moves are excluded), compiled from the Federal Reserve's meeting calendars and
saved to `fomc_dates.csv` beside this file. The schedule is published a year ahead, so trading
on it is not lookahead.

**Rule.**
- **F1 (PRIMARY):** IEF (7-10 year Treasuries), long from the close of t-2 to the close of
  t+1, where t is the announcement session. That earns the returns of sessions t-1, t and t+1.
  Cash otherwise. MOC orders.
- F2: the same with TLT (20+ years), reported.
- Reported: the share of IEF's and TLT's buy-and-hold return earned inside the windows, before
  2020 and from 2020.

**Costs.** $15k, $0 commission, 2 bps per side, SEC/FINRA. About 16 trades a year, so costs
barely matter. Sensitivity: 5 bps.

**Pass.** Umbrella D1-D3 on F1, plus the window return must be positive from 2020 (out of
sample).

## Addendum A (2026-11-24, after the IEF result, before running): the equity side

The same windows, dates and costs, applied to SPY. This tests the stock-market announcement
premium ([Savor & Wilson, *JFQA* 2013](https://doi.org/10.1017/S0022109013000227); [Lucca &
Moench, *JF* 2015](https://doi.org/10.1111/jofi.12196)), which the strategy survey lists as
faded since about 2015 (Kurov, Wolfe & Gilbert 2021). A second asset on the same windows,
chosen after seeing IEF, so it counts as an extra test. Judged on D1 (financing-aware,
amendment 2: T-bill + 1.5% only while held), D2 and D3. Also reported: the per-window mean
before vs from 2015, and before vs from 2020, with the 2-weeks-later placebo.

## Addendum B (2026-11-24, before running): mechanism checks on gold and the dollar

If FOMC windows carry news that lowers expected US short rates (Hillenbrand), rate-sensitive
assets should move predictably in the same windows. **Directional predictions, fixed now:** GLD
rises (a zero-yield asset gains when rates are expected lower) and UUP falls (a lower US rate
path weakens the dollar). Test: the mean per-window return (sessions t-1 .. t+1) against the
same windows shifted two weeks later (placebo), for 2002-2019 and 2020-2026. A check
"confirms" if the in-window mean has the predicted sign in both periods and beats its placebo
in both. This is evidence about the IEF result's mechanism, not a new strategy. No sleeve is
scored.
