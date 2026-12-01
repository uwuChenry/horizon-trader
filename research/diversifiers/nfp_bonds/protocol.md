# Protocol: Treasuries on jobs-report days (written 2026-11-24, before running)

**Idea.** If bondholders are paid for bearing scheduled macro announcement risk, the FOMC-window
premium ([fomc_bonds](../fomc_bonds/README.md)) should have a counterpart on other scheduled
releases. The monthly Employment Situation (nonfarm payrolls, 08:30 ET) is the largest regular
macro release for Treasuries. [Savor & Wilson, *JFQA* 2013](https://doi.org/10.1017/S0022109013000227)
find most of the equity premium is earned on announcement days (CPI, employment, FOMC). This
tests the bond side on jobs days. **Directional prediction, fixed now:** IEF's mean return on
release days is positive and above a placebo (the same weekday one week later).

**Dates.** Employment Situation release dates 2008-01 to 2026-11 from the BLS's per-year
release schedules ([nfp_dates.csv](nfp_dates.csv); 226 releases, with the 2013 and 2025
shutdown delays as published). The schedule is published a year ahead.

**Rule.**
- **N1 (PRIMARY):** IEF held over the release session only: bought at the close of t-1, sold at
  the close of t (MOC).
- Reported: t-1..t (2 sessions), and TLT on N1.

**Costs.** $15k, $0 commission, 2 bps per side, SEC/FINRA. D1 is financing-aware (amendment 2).

**Pass.** Umbrella D1-D3, plus the release-day mean above the placebo in both 2008-2016 and
2017-2026.
