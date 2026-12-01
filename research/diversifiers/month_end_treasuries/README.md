# End-of-month Treasury returns (2026-11-24)

> **Re-scored 2026-11-24** ([../rescore/README.md](../rescore/README.md)): D3 now charges the
> overlay's margin interest (amendment 3). Adding the sleeve lifts the book 0.81/0.65 ->
> 1.12/0.72 by half, versus 1.15/0.80 before. It still passes, so it stays a **candidate**.

**Verdict: candidate, the first rule-passing one in this study. IEF held over the last two
sessions of each month earns about 15 bps a month out of sample, uncorrelated with everything,
but only at cheap execution.** Index rebalancing makes managers and insurers buy coupon
Treasuries into each month's last trading day ([Hartley &
Schwarz](https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf);
the [New York
Fed](https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/)
finds Treasury volume is 58% higher that day). Holding IEF from the close two sessions before
month-end to the month's last close earned:
- +27.3 bps a month in 2002-10 (t 4.6),
- +12.0 bps in 2011-18 (t 2.5),
- **+15.3 bps in 2019-26 (t 2.7)**, after the paper's data, against -0.3 bps in a placebo
  window 10 sessions earlier.

It passes all rules: D1 financing-aware Sharpe 0.88 and 0.35 by half; correlation with the
book 0.02, tail beta 0.01; added at half the book's volatility it lifts the book from 0.81 to
1.15 and from 0.65 to 0.80. Full-sample t 2.7 (3.7 from 2002). **Two caveats.** In 2011-18 the
window didn't beat its placebo (+12.0 vs +12.8 bps). And it needs cheap fills: at 5 bps per side
the second half falls to zero.

Rules written first: [protocol.md](protocol.md). D1 uses the financing-aware rule (amendment 2
in [../protocol.md](../protocol.md)), adopted before this study ran. Code:
`uv run python -m horizon_trader.diversifiers.month_end_treasuries`. IEF/TLT total return, MOC
entries and exits, 2 bps per side.

| Variant | 2002-10 bps/month (t) [placebo] | 2011-18 | **2019-26 (out of sample)** | Sharpe (financing-aware) | h1 / h2 | 2019+ Sharpe |
|---|---|---|---|---|---|---|
| **M1 IEF, last 2 sessions (primary)** | +27.3 (4.60) [+9.8] | +12.0 (2.51) [+12.8] | **+15.3 (2.67) [-0.3]** | 0.76 (t 3.7) | 1.07 / 0.38 | 0.48 |
| TLT, last 2 sessions | +48.0 (4.31) [+12.4] | +23.9 (2.13) [+30.8] | +17.4 (1.48) [-4.4] | 0.72 | 1.14 / 0.26 | 0.29 |
| IEF, last session only | +16.8 (4.00) [+3.1] | +6.6 (1.94) [+8.6] | +8.7 (2.14) [-1.8] | 0.49 | 0.64 / 0.31 | 0.25 |

(The umbrella evaluator scores from 2008, where the book starts: Sharpe 0.63, t 2.73, halves
0.88 / 0.35.)

**Costs decide it** (M1, slippage per side): 0 bp, Sharpe 1.00 (2019+ 0.73); 2 bp, 0.76
(0.48); 5 bp, 0.38 (0.10, half 2 -0.03); 10 bp, -0.24. IEF quotes about 1 bp wide and MOC fills
print at the official close, so 2 bp is realistic for $15k. At IBKR Tiered, 24 orders a year
cost about $8.

**How it fits.** Month-end windows (24 sessions a year) and FOMC windows (24 a year) overlap on
only about 3.6 sessions. So a "Treasury calendar" sleeve holding IEF in either window is
invested about 44 sessions a year and stays near-uncorrelated with the book. See the
umbrella's combined table.

**What would kill it:** the 2011-18 placebo result says part of the window return in that
period was ordinary bond drift. If 2027+ forward data show the month-end gap at or below the
placebo, it is gone, like the auction cycle before it ([treasury_auctions](../treasury_auctions/README.md)).

## Addendum A: mechanism check across bond ETFs ([mechanism.txt](mechanism.txt))

Predictions fixed before running ([protocol.md](protocol.md), addendum A). If index
rebalancing drives the effect, other index-tracked bond funds should show it, and short
Treasuries (SHY) least.

| ETF | Index | 2002-2018 last-2-sessions mean (t) vs placebo | 2019-2026 (t) vs placebo | Prediction |
|---|---|---|---|---|
| IEF | 7-10y Treasuries | +19.8 bps (5.14) vs +11.2 | +15.3 (2.67) vs -0.3 | (reference) |
| AGG | US aggregate | +12.7 (5.81) vs +5.2 | +10.2 (2.56) vs +0.6 | confirmed |
| BND | US aggregate | +13.5 (4.97) vs +7.0 | +11.2 (2.80) vs +0.3 | confirmed |
| LQD | IG corporates | +18.9 (5.23) vs +3.6 | +14.8 (2.63) vs +0.7 | confirmed |
| TIP | TIPS | +20.4 (5.15) vs +6.1 | +8.7 (1.46) vs -3.4 | confirmed (weaker) |
| SHY | 1-3y Treasuries | +5.7 (7.59) vs +3.0 | +6.1 (4.51) vs +0.7 | smallest, as predicted |

**All predictions hold.** The month-end bump appears across index-tracked bond funds, scales
with duration, and keeps beating the placebo out of sample. That is the signature of
benchmark-driven month-end buying, not a quirk of one ETF.

**Data artifact ruled out.** Bond ETFs pay monthly, and a dividend recorded a day early would
create a fake month-end gain in adjusted prices. Checked against Massive's raw exchange prices
for 2021-26: the window's mean daily return is identical raw and adjusted (IEF +9.29 bps, AGG
+5.86, LQD +6.54). yfinance's ex-dates fall on the month's first session 92% of the time,
never inside the window. On those dates raw prices drop by about the dividend (IEF -21.9 bps vs
a 26.0 bps dividend), so the dates are right.

**Most recent (2025-26):** +16.4 bps a month on average, positive in 13 of 22 months, the same
size as the long run.

## Where in the calendar it comes from (reported; [quarter_split.txt](quarter_split.txt))

| IEF last 2 sessions | 2002-2018 (t) vs placebo | 2019-2026 (t) vs placebo |
|---|---|---|
| Quarter-end months | +16.7 bps (2.88) vs +9.7 | +11.2 (1.18) vs +9.3 |
| Other months | +21.4 (4.26) vs +12.0 | **+17.3 (2.40) vs -5.0** |

It is not a quarter-end effect. Ordinary months carry at least as much, which fits routine
monthly index rebalancing rather than quarterly insurer or pension activity. Both sessions
contribute: in 2019-26, T-1 averaged +6.5 bps and T +8.7 bps. None of this is used to resize or
re-time the sleeve; that would be fitting.

## Forward test: the schedule

`uv run python -m horizon_trader.diversifiers.treasury_calendar [--months 12]` prints the
upcoming entry and exit closes for the Treasury calendar sleeve: month-end windows plus the
FOMC windows of [fomc_bonds](../fomc_bonds/README.md), merged where they touch. It uses the
repo's NYSE holiday list and the Fed's 2026-27 meeting calendar (2027 marked tentative by the
Fed). From 2026-11-24 it shows 18 round trips and 49 sessions in 13 months. The first is: buy
IEF at the close of 2026-11-25 (Thanksgiving week), sell at the close of 2026-11-30. It places
no orders. Running it as a paper sleeve is the owner's call (a small runner, or by hand). Judge
it after 12 months on the mean month-end and FOMC window returns against zero and against the
placebo windows.
