# Protocol: end-of-month Treasury returns (written 2026-11-24, before running)

**Idea.** Bond indexes are rebalanced at month-end: new issues enter, and index duration is
extended to replace maturing bonds. Index-tracking managers and insurers buy coupon Treasuries
into the last trading day, so prices rise predictably just before month-end. [Hartley &
Schwarz, "Predictable End-of-Month Treasury
Returns"](https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf):
buying coupon Treasuries just before month-end and selling on the last day earns about 20 bps
a month at the 10-year maturity. The [New York
Fed](https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/)
finds Treasury volume is 58% higher on the last trading day, from passive funds' rebalancing.
**The paper's data end around 2018, so 2019-2026 is out of sample.** Its dates are mechanical,
like the FOMC windows, and unrelated to the equity book.

**Rule.**
- **M1 (PRIMARY):** IEF, long from the close of T-2 to the close of T, where T is the month's
  last trading session. That earns the returns of sessions T-1 and T, 2 sessions a month.
  Cash otherwise. MOC orders. T is known in advance (the NYSE calendar).
- Reported: TLT on the same rule, and IEF on session T only.

**Costs.** $15k, $0 commission, 2 bps per side, SEC/FINRA (about 24 trades a year). D1 is
financing-aware (amendment 2): T-bill + 1.5% charged only while held.

**Pass.** Umbrella D1-D3, plus the per-month mean must be positive in 2019-2026 (out of
sample). Also reported: per-month mean and t by block, and a placebo window (the same 2
sessions, 10 sessions earlier).

## Addendum A (2026-11-24, after the IEF result, before running): mechanism check

If month-end index rebalancing (duration extension, new issues entering the index) drives the
effect, the last-2-sessions window should also be positive and beat its placebo (10 sessions
earlier) in **other index-tracked bond ETFs**: AGG and BND (aggregate index), LQD (investment
grade corporates) and TIP (TIPS index). It should be **smallest in SHY** (1-3 year Treasuries,
where duration extension barely matters). Fixed predictions: AGG, BND, LQD and TIP have
window > placebo in 2019-2026, and SHY's window mean is below IEF's. Evidence about the
mechanism, not new strategies; no sleeve is scored.
