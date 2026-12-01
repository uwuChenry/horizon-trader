# Protocol: front-running 60/40 rebalancing (written 2026-11-24, before running)

**Source.** [Harvey, Mazzoleni & Melone, "The Unintended Consequences of Rebalancing", NBER
w33554](https://www.nber.org/papers/w33554) (2025, revised Jan 2026), Section 4 and Appendix B.
When stocks have outperformed bonds, threshold and month-end rebalancers sell stocks and buy
bonds, which predicts lower stock-minus-bond returns the next day: 16-17 bps per standard
deviation of the signal. The paper's long/short S&P vs 10-year note futures strategy has a
Sharpe of 1.11 (about 1 net of costs) over **1997-09 to 2023-03**. Its CAPM alpha is 9.6%/yr
with skew +5.2, and the Sharpe is 0.90 without 2008-09 and March 2020. **Everything after
2023-03-17 is out of sample for the paper.**

**Signals (Appendix B, implemented literally).** A simulated 60/40 portfolio of S&P 500 (SPY
total return) and the 10-year note (IEF total return). The weight drifts as
w' = w(1+Rs) / (w(1+Rs) + (1-w)(1+Rb)).
- Threshold, band d: the weight resets to 60% on day t+1 when |w_t - 60%| >= d, otherwise it
  drifts. Signal_d = w - 60%. Threshold signal = the mean over d = 0%, 0.1%, ..., 2.5% (26
  values).
- Calendar: the weight resets to 60% on the first business day of each month, otherwise it
  drifts. Signal = w - 60%.

**Strategy weight at the close of t** (applied to the stock-minus-bond return of t+1):
w_t = 0.5 x (-Threshold_t / 1.5%) + 0.5 x CalMod_t, where
- CalMod_t = sign(-Calendar_t) on the month's last 5 trading days,
- CalMod_t = sign(Calendar on the 5th-to-last trading day of the previous month) on the first
  trading day of a month (the paper's "Calendar_-4" reversal; its exact day index is
  ambiguous, and this is the start of the last-week window),
- CalMod_t = 0 otherwise.

The position is w_t in SPY and -w_t in IEF, so w > 0 means long stocks and short bonds.

**Variants (fixed now):**
- **P0 replication:** the paper's timing (signal at close t, held close t to close t+1),
  weights uncapped, gross of costs. It is not implementable as written, because the signal
  needs the close it trades at, so it can't pass. It shows whether the effect exists in ETF
  data.
- **P1 MOC timing:** the same timing, |w| capped at 1 (each leg at most 100% of equity, gross
  at most 2x), with costs. Implementable only by computing the signal from prices a few
  minutes before the close and trading market-on-close, so it is mildly optimistic.
- **P2 next-open (PRIMARY, decides pass/fail):** the signal at close t is traded at the open of
  t+1 and held to the open of t+2. Capped at |w| <= 1, with costs. Fully implementable with no
  lookahead.
- Reported only: the Threshold-only and Calendar-only halves of P2.

**Costs.** $15k, $0 commission. 5 bps slippage per side on traded notional (SPY, IEF), SEC and
FINRA fees on sells, 0.5%/yr borrow on the short leg. 1 bp slippage is reported as a
sensitivity.

**Sample.** 2002-08 (IEF inception plus a month) to 2026-11. Also reported: in the paper's
sample (to 2023-03-17) vs out of sample (2023-03-18 on).

**Pass:** umbrella D1-D3 on P2. One extra requirement, since the paper's own sample is
in-sample here: **P2's Sharpe must be > 0 out of sample (2023-03-18 on)**.
