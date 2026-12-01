# Treasuries on jobs-report days (2026-11-24)

**Verdict: dead. Treasuries earn no premium on jobs-report days, so the FOMC window effect is
specific to the Fed, not a general announcement premium.** On the 226 Employment Situation
release days, 2008-2026 (BLS schedules), IEF returned -0.9 bps on average in 2008-16 (t -0.16,
placebo a week later +2.8) and -8.0 bps in 2017-26 (t -1.56, placebo -7.8). TLT shows the same
(-11.1 and -12.5 bps). The prediction (release-day mean positive and above the placebo) fails in
both periods. The sleeve lost 1.0% a year (Sharpe -0.60) and lowers the book's Sharpe in both
halves.

Rules written first: [protocol.md](protocol.md). Dates: [nfp_dates.csv](nfp_dates.csv), from
the BLS's per-year release schedules (2013 and 2025 shutdown delays as published). Code:
`uv run python -m horizon_trader.diversifiers.nfp_bonds`.

| | 2008-2016 release-day mean (t) | Placebo | 2017-2026 release-day mean (t) | Placebo | Sleeve Sharpe |
|---|---|---|---|---|---|
| **IEF, release session (primary)** | -0.9 bps (-0.16) | +2.8 | -8.0 (-1.56) | -7.8 | **-0.60** (halves -0.35 / -0.85) |
| IEF, sessions t-1 .. t | | | | | -0.42 |
| TLT, release session | -11.1 (-0.97) | +6.9 | -12.5 (-1.16) | -15.0 | -0.50 |

**What it means for the FOMC lead.** If the FOMC result were a generic "paid for announcement
risk" premium, jobs days, the biggest scheduled bond-market release, should show it too. They
don't. That fits [Hillenbrand](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3550593)'s
account: what moves yields down in FOMC windows is Fed communication about the path of rates,
not macro uncertainty being resolved. The FOMC lead is narrower and more specific, which cuts
both ways: there is a clear mechanism, but it depends on how the Fed communicates.
