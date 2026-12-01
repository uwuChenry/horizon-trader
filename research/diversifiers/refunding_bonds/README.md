# Treasuries before Treasury refunding announcements (2026-11-24)

**Verdict: dead as an addition to the Treasury calendar. The published effect replicates in
IEF, but mostly on days the month-end window already holds.**

[Wang & Zhao (2024)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295) find that
Treasuries rally on the session before each quarterly borrowing-estimates release ("pre-TRA").
- **It replicates:** IEF earned **+15.7 bps on those sessions in 2002-23 (t 3.7)** against +1.3
  bps on other days, and +9.5 bps in 2024-26 (t 1.1, 12 events), after the paper's sample.
- **But it overlaps month-end:** the release is a Monday around the turn of Jan/Feb, Apr/May,
  Jul/Aug and Oct/Nov, so the session before it is usually the month's last. **57 of the 97
  pre-TRA sessions are in the month's last two sessions**, which the
  [month-end window](../month_end_treasuries/README.md) already holds.
- **The 40 new sessions don't pass:** they earned +4.2 bps (t 0.75; +1.5 and +2.3 by in-sample
  half, +14.8 in 2024-26 on 7 events). The pre-registered rule needs t >= 2, so it is dead.
- **Adding those 40 days doesn't help the sleeve:** the Treasury calendar's 2008-26 Sharpe goes
  from 0.86 to 0.84 (1.18 / 0.50 -> 1.13 / 0.53 by half).

Rules written first: [protocol.md](protocol.md).
- **Code:** `uv run python -m horizon_trader.diversifiers.refunding_bonds`.
- **Dates:** 100 quarters, 2002-26, read from each Treasury press release by `scrape_dates.py`.
  The results are in [refunding_dates.csv](refunding_dates.csv), with each page's title.
  - **Every readable release is a Monday**, two days before the Wednesday statement.
  - **2015 Q3 is the one gap:** its release is a PDF, so the date is inferred as the statement
    date minus 2 days and flagged in the file.
- **Results:** [results.csv](results.csv), [decomposition.txt](decomposition.txt).

| IEF, per session | n | Mean (t) | Placebo |
|---|---|---|---|
| All pre-TRA sessions, 2002-23 (replication) | 85 | **+15.7 bps (3.70)** | other days +1.3 |
| All pre-TRA sessions, 2024-26 (out of sample) | 12 | +9.5 (1.15) | other days +0.7 |
| **New pre-TRA sessions (not in month-end or FOMC windows), all (primary)** | 40 | **+4.2 (0.75)** | -1.1 |
| New, 2002-12 / 2013-23 / 2024-26 | 14 / 19 / 7 | +1.5 / +2.3 / +14.8 | -17.6 / +7.3 / +9.2 |

TLT tells the same story: +25.3 bps on all pre-TRA sessions in sample (t 2.9), and +1.2 bps
(t 0.1) on the new ones.

**For the record, the standalone pre-TRA sleeve passes D1-D3 mechanically** (t 2.11, D3 0.81 /
0.65 -> 1.06 / 0.66). As the protocol said beforehand, that doesn't decide anything:
- **D3 needs about 4x IEF on 4 sessions a year,** which isn't implementable.
- **The sleeve is 59% month-end days** the calendar already trades.
- **Its second-half Sharpe is only 0.10.**

## Observed after the fact (not a test, don't act on it)

Within the month-end window, sessions that are also pre-TRA earned more than the rest:

| | n | Mean (t) |
|---|---|---|
| Month-end sessions that are also pre-TRA | 57 | **+22.4 bps (4.44)** |
| Other month-end sessions | 525 | +7.7 bps (4.62) |

By period, pre-TRA vs the rest:

| Period | Pre-TRA month-end | Other month-end |
|---|---|---|
| 2002-12 | +32.3 | +12.0 |
| 2013-23 | +15.8 | +2.7 |
| 2024-26 | +2.0 (5 events) | +11.9 |

Two readings fit:
- **Fiscal news:** it adds to the month-end flow, which is the paper's uncertainty-resolution
  story.
- **The months themselves:** the month-ends of Jan/Apr/Jul/Oct differ for some other reason.

It is one cut chosen after seeing the data, and it has gone the other way in the newest data.
Sizing up on those month-ends would be data-mining. The Treasury calendar already holds these
sessions at 1x.

## What it means

- **This is the third Treasury announcement study.** The FOMC window survives on its own days.
  Jobs-report days ([nfp_bonds](../nfp_bonds/README.md)) and the new pre-refunding days don't.
- **The published pre-TRA gain in ETFs is largely the month-end effect** under another name.
  The paper's end-of-month fixed effect doesn't fully absorb it, which may be because it
  controls only the last day of the month.
- **Nothing changes in the Treasury calendar or its frozen forward test.**
