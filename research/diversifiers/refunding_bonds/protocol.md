# Protocol: Treasuries before Treasury refunding announcements (written 2026-11-24, before any return was computed)

**Claim being tested.** [Wang & Zhao (2024), "Pre-Refunding Announcement Gains in U.S.
Treasurys"](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295) ([working
paper](https://chenwang.one/files/pretra.pdf)):
- **The effect:** medium and long Treasuries earn large returns on the trading day before each
  Treasury Refunding Announcement (TRA).
- **The TRA date:** the release of the quarterly marketable borrowing estimates, usually a
  Monday at 3 pm in the first week of Feb/May/Aug/Nov.
- **Size:** 10-year +12.6 bps vs +1.8 on other days, 30-year +24.3 vs +1.9, over Q4 1991 to
  Q4 2023.
- **ETFs:** IEF and TLT are significant too. The effect survives day-of-week and end-of-month
  fixed effects (10-year +13.5 bps, 2004-23).
- **Their explanation:** fiscal uncertainty resolves ahead of the announcement, lowering the
  term premium.

**Why it fits this study.** It is Treasury announcement risk, like the [FOMC
window](../fomc_bonds/README.md), and it is uncorrelated with equities by construction. Their
sample ends in Q4 2023, so 2024-26 (12 events) is out of sample. It is one session per
quarter, so it can only matter as an add-on to the Treasury calendar sleeve.

**Why the prior is modest.**
- The pre-TRA day is often the jobs-report Friday. IEF on jobs-report days was no better than
  placebo ([nfp_bonds](../nfp_bonds/README.md)).
- That Friday is often a month's last session, where the month-end window already holds IEF.

## Data and dates

- **Dates:** each quarter's borrowing-estimates press release on home.treasury.gov
  (`scrape_dates.py` reads the publication date on each page; `refunding_dates.csv` keeps the
  date and title for checking).
- **The event and window:** E = the borrowing-estimates release date. P = the last NYSE session
  before E, as in the paper. The refunding statement, usually on the Wednesday, is a separate
  release and isn't the event.
- **Returns:** IEF (primary) and TLT, close to close, from adjusted closes. Sample from IEF's
  first full quarter (2002-08) to 2026-11.
- **Costs:** a sleeve buys at the close before P and sells at the close of P (MOC), at 2 bps
  per side.

## Tests (all reported; the primary one decides)

1. **Replication** (reported, not decisive): IEF's mean return on P sessions against all other
   sessions:
   - in sample: 2002-08 to 2023-12;
   - out of sample: 2024-01 to 2026-11.
   TLT the same.
2. **Primary: P sessions that the Treasury calendar doesn't already hold** ("new P"): not in
   the month's last 2 sessions and not in an FOMC window t-1..t+1.
   - **Placebo:** the session 10 sessions before each new P, with the same exclusions.
   - **Passes** if:
     - the new-P mean IEF return over the whole sample is above zero with t >= 2;
     - it is positive in both in-sample halves (2002-2012, 2013-2023);
     - it is positive out of sample (2024-26; no significance asked for 12 or fewer events);
     - and it is above the placebo mean.
   - **Inconclusive** if t is between 1 and 2 with the right sign in every period.
   - **Dead** otherwise.
3. **Effect on the sleeve** (reported): the Treasury calendar at 1x IEF (month-end + FOMC)
   with and without the new P days. Sharpe with financing charged only while held (amendment
   2), by half (2008-2016, 2017-2026, matching the umbrella). Also D1-D3 of the standalone P
   sleeve from `diversifiers.evaluate`, for the record. At 4 sessions a year, D3's
   half-the-book's-vol weight would mean about 5x IEF, which isn't implementable, so D3 doesn't
   decide.

Nothing is tuned: no other windows (P-2..P, E itself, the Wednesday statement), maturities or
filters. If the primary test passes, the next step is to add the new P days to the frozen
forward test as a separate component, judged the same way as M and F.
