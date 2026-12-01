# Fear + momentum, long/short SPY timing (2026-11-24)

**Verdict: no-go. 0 of 12 pre-registered rules beat SPY buy-and-hold on Sharpe in both halves.
Shorting made every rule worse.** All 8 long/short rules had a lower Sharpe than their long/flat
twins. The owner's idea in its direct form (short when SPY and F&G are both falling, long when
both turn up) lost 6%/yr over 5 days and made 1.7%/yr over 20 days, against 13.4% buy-and-hold.
F&G's rate of change adds something over price alone only at 20 days (Sharpe 0.72 vs 0.58), and
even there it stays below buy-and-hold (0.75). The most solid number is the textbook 12-month
trend rule (long/flat): the same 10.6% CAGR as SPY since 1994, with a -32% max drawdown
instead of -55% and alpha t = 2.1. It still fails the pre-registered rule, because all of its
edge came in 2000-02 and 2008, and it lagged in 2010-2026.

Rules written first: [protocol.md](protocol.md). Code: `src/horizon_trader/macro/fear_momentum.py`
(tests: `tests/test_fear_momentum.py`). Round 1: [../README.md](../README.md).

## Hypothesis and rationale
"Falling prices plus falling sentiment means more downside: be short. Sentiment turning up
from fear means the recovery has started: be long." Two known effects could support it.
Time-series momentum ([Moskowitz, Ooi & Pedersen 2012](https://doi.org/10.1016/j.jfineco.2011.11.003);
[Faber 2007](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461)) says trends persist
for months. Round 1 found that returns after fear are somewhat above average. Against it:
CNN's F&G already contains S&P 500 momentum and VIX, so its rate of change is partly price
momentum again, and SPY tends to reverse at weekly horizons.

## Results
Costs are 5 bps per side and 0.30%/yr borrow on shorts. Cash and short collateral earn T-bills
(generous at $5k). Alpha and beta are measured vs SPY on daily excess returns; the t-stat uses
Newey-West standard errors (5 lags).

| Rule | CAGR | Sharpe | halves | Max DD | Short | Trades/yr | Beta | Alpha (t) | Control Sharpe |
|---|---|---|---|---|---|---|---|---|---|
| **SPY B&H 1994-2026** | 10.6% | 0.50 | 0.28 / 0.77 | -55% | | | 1.00 | | |
| Faber 10m, long/flat | 9.3% | 0.56 | 0.63 / 0.49 | -25% | 0% | 1.4 | 0.49 | 2.7% (1.8) | |
| TSMOM 12m, long/flat | 10.6% | 0.60 | 0.55 / 0.64 | -32% | 0% | 0.7 | 0.60 | 3.0% (2.1) | |
| Faber 10m, long/short | 5.5% | 0.25 | 0.47 / -0.01 | -42% | 22% | 1.4 | -0.03 | 4.9% (1.7) | |
| TSMOM 12m, long/short | 8.5% | 0.40 | 0.41 / 0.39 | -44% | 20% | 0.7 | 0.20 | 5.6% (2.0) | |
| C-VIX long/flat | 8.1% | 0.45 | 0.28 / 0.62 | -44% | 0% | 11.8 | 0.59 | 0.9% (0.6) | 0.50 |
| C-VIX long/short | 3.8% | 0.16 | 0.11 / 0.23 | -59% | 16% | 11.8 | 0.19 | 1.3% (0.4) | 0.14 |
| **SPY B&H 2011-2026** | 13.4% | 0.75 | 0.74 / 0.77 | -32% | | | 1.00 | | |
| D5 long/short (owner's rule, 1 week) | -6.0% | -0.39 | -0.26 / -0.50 | -70% | 43% | 32 | -0.20 | -4.0% (-1.0) | -0.87 |
| D5 long/flat | 4.5% | 0.32 | 0.39 / 0.27 | -24% | 0% | 32 | 0.40 | -1.6% (-0.8) | -0.06 |
| D20 long/short (owner's rule, 1 month) | 1.7% | 0.09 | 0.16 / 0.03 | -47% | 38% | 11 | -0.25 | 4.5% (1.2) | -0.06 |
| D20 long/flat | 8.7% | 0.72 | 0.69 / 0.74 | -23% | 0% | 11 | 0.38 | 2.6% (1.4) | 0.58 |
| C-FG long/short | 8.6% | 0.49 | 0.66 / 0.36 | -33% | 8% | 8.6 | 0.36 | 3.6% (1.0) | 0.20 |
| C-FG long/flat | 11.6% | 0.76 | 0.82 / 0.71 | -24% | 0% | 8.6 | 0.68 | 1.9% (1.0) | 0.67 |

D = SPY and F&G both falling over N days -> short or cash, both rising -> long. C = long above
the 200-day average; below it, long only during a "rebound" (F&G low < 25 in the last 20 days
and rising over 5, or VIX high > 30 and falling over 5), otherwise short or cash. Controls: the
same rules without F&G or VIX.

Returns in key years:

| Rule | 2000-02 | 2008 | 2020 | 2022 | 2025 |
|---|---|---|---|---|---|
| SPY B&H | -37.7% | -36.8% | +18.2% | -18.0% | +17.7% |
| TSMOM 12m long/flat | -8.5% | -4.9% | +2.6% | -11.6% | +17.7% |
| Faber 10m long/short | +26.0% | +34.5% | +6.9% | -27.2% | +3.6% |
| C-VIX long/flat | -13.6% | -25.1% | +13.5% | -15.3% | +18.0% |
| 200-day long/flat (control) | -16.3% | -2.8% | +6.4% | -12.1% | +11.5% |
| D5 long/short | | | +6.4% | -31.3% | -11.7% |
| D20 long/flat | | | +12.1% | -5.8% | +12.3% |

## Diagnosis
1. **Shorting the index fights the equity premium.** While short you pay SPY's ~7%/yr excess
   drift plus dividends and borrow. Rallies inside bear markets and V-shaped recoveries (2020,
   April 2025) hit the shorts hardest. D5 long/short lost 31% in 2022, a down year for the
   market. Faber long/short made +26% and +35% in the two long bears, then lost 27% in 2022.
2. **One-week rates of change are noise that mean-reverts.** Price alone over 5 days (P5
   long/short) lost 13%/yr with a -90% drawdown. Adding F&G halves the damage but stays
   negative.
3. **"Go long when the recovery starts" failed in the only sample with real bear markets.**
   C-VIX bought every VIX-falling rebound below the 200-day average and lost 25% in 2008. The
   plain 200-day rule lost 2.8% that year. In a long bear market, falling fear is often only a
   bear-market rally.
4. **The best F&G rows are a selection from a mild sample.** C-FG long/flat (0.76) and D20
   long/flat (0.72) are the best 2 of 12, from 2011-2026, which had one real bear market.
   Neither beats buy-and-hold in 2019-2026.
5. **Trend timing on one index is insurance, not alpha.** TSMOM's alpha (t = 2.1) is real in
   the data, but it comes from 2 bear markets. It gave up 15 points in 2020's V-shaped
   recovery. That is about 2 independent events in 32 years, too few to prove anything.

## Decision and next steps
- Trade none of these.
- Stop iterating on single-index timing rules. Two rounds produced 27 rules on about 10
  independent regime changes; the best rows are within noise, and every new variant raises
  the chance of a false discovery.
- What already works in this repo for the same intuition is diversified, not single-index:
  - Trend across many assets (the `position_trend` sleeve, Sharpe 0.73; MOP used 58 futures).
  - Vol-managed SPY (`position_volmanaged`, Moreira-Muir, the most robust sleeve here). It
    cuts exposure when realized volatility is high, without trying to call the turn.
  The daily book holds both. If more drawdown control is wanted, raise those allocations
  rather than add a sentiment timer.
