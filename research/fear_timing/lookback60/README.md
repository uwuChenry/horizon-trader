# 60-day trend filter, long or cash (and long/short) on SPY and QQQ (2026-11-24)

**Verdict: it fails both pre-registered tests on SPY.** It does cut the drawdown (-26% vs -55%
since 1994), but it gives up 2.2 points a year (8.4% vs 10.6%). Holding SPY at the same 72%
average exposure with the rest in T-bills earns about the same (8.6%). So the rule buys a
smaller drawdown with return; it doesn't add any. The online reasoning ("selloffs are fast, so
dodge them") is backwards. A 60-day rule is too slow for fast crashes: in 2020 it sold after
SPY had fallen 10% and lagged SPY through the rebound. It helps in slow bear markets (2000-02,
2008). It sat out all 20 of SPY's worst days but also 19 of the 20 best, because they come in
the same weeks. 60 days also looks lucky: the 40- and 90-day versions are much worse (Sharpe
0.24 and 0.38 vs 0.54). The textbook 12-month version is better on every count. **Shorting
instead of going to cash made all four versions worse** (SPY: 3.2%/yr, Sharpe 0.13).

Rules written first: [protocol.md](protocol.md) (the long/short rows are an addendum, added
after the long/cash results). Code: `src/horizon_trader/macro/trend_lookback.py`
(tests: `tests/test_trend_lookback.py`). Earlier rounds: [fear](../README.md),
[fear + momentum](../momentum/README.md).

## Results
Signal at the close, trade at the next open, 5 bps per side, cash earns T-bills. SPY from
1994-01-28, QQQ from 2000-03-09 (after the longest lookback). Note that QQQ's window starts at
the dot-com peak.

| Rule | CAGR | Sharpe | halves | Max DD | In market | Round trips (won) | Return test | Drawdown test |
|---|---|---|---|---|---|---|---|---|
| **SPY buy & hold** | 10.6% | 0.50 | 0.28 / 0.77 | -55% | 100% | | | |
| SPY at 72% + T-bills (same exposure, no timing) | 8.6% | 0.50 | | -42% | 72% | | | |
| SPY R1: 60-day return > 0 | 8.4% | 0.54 | 0.48 / 0.61 | **-26%** | 72% | 176 (46%) | fail | fail (by 0.2 pts of CAGR) |
| SPY R2: above 60-day average | 5.7% | 0.33 | 0.24 / 0.43 | -32% | 70% | 266 (37%) | fail | fail |
| SPY R1 long/short | 3.2% | 0.13 | 0.21 / 0.03 | -45% | net 43% | 176 | fail | fail |
| SPY R2 long/short | -1.9% | -0.14 | -0.06 / -0.24 | -68% | net 41% | 266 | fail | fail |
| **QQQ buy & hold** | 7.4% | 0.33 | -0.15 / 0.84 | -83% | 100% | | | |
| QQQ R1 | 4.9% | 0.26 | -0.17 / 0.57 | -58% | 68% | 154 (44%) | fail | fail |
| QQQ R2 | 6.3% | 0.35 | 0.09 / 0.55 | -49% | 66% | 195 (32%) | fail | **pass** |
| QQQ R1 long/short | -3.2% | -0.05 | | -72% | | 154 | fail | fail |
| QQQ R2 long/short | -0.8% | 0.04 | | -62% | | 195 | fail | fail |

The return test requires a higher Sharpe than buy-and-hold in both halves, plus beating the
same-exposure mix. The drawdown test requires a max drawdown at most 60% of buy-and-hold's in
both halves, with CAGR within 2 points. One pass in 8 tries (QQQ R2, the secondary check, which
fails on SPY) is noise.

**Lookback curve** (R1 on SPY; reported only to check whether 60 is special):

| Lookback | 20d | 40d | **60d** | 90d | 120d | 200d | 252d |
|---|---|---|---|---|---|---|---|
| CAGR | 5.9% | 4.7% | 8.4% | 6.4% | 8.1% | 9.0% | **10.3%** |
| Sharpe | 0.35 | 0.24 | 0.54 | 0.38 | 0.49 | 0.52 | **0.60** |
| Max DD | -40% | -50% | -26% | -30% | -28% | -30% | -29% |
| Round trips | 388 | 287 | 176 | 162 | 125 | 74 | 50 |

60 days is a spike between two much worse neighbors. That is what a parameter picked in
hindsight looks like, and it may be why "60" circulates online. 252 days (12 months, the
textbook time-series momentum rule tested in [round 2](../momentum/README.md)) gets nearly
SPY's return with about half the drawdown and a third of the trades.

## Does it dodge the fast selloffs?
Days sat out (SPY open-to-open, 1994-2026):

| | Worst 20 days | Best 20 days | Worst 1% | Best 1% | Time out |
|---|---|---|---|---|---|
| R1 (60-day return) | 20 of 20 | **19 of 20** | 82% | **87%** | 28% |
| R2 (60-day average) | 20 of 20 | 19 of 20 | 77% | 88% | 30% |

It dodges the worst days and misses even more of the best ones. Big up days happen inside
selloffs (bear-market rallies, the turn), so you can't sit out one without the other.

Every SPY drawdown of 15% or more, R1:

| Peak | Trough | SPY depth | SPY down when R1 first sold | R1, peak to trough | R1 vs SPY, peak to recovery | Switches |
|---|---|---|---|---|---|---|
| 1998-07 | 1998-08 | -19% | -9% | -12% | -2 pts | 6 |
| 2000-03 | 2002-10 | -48% | -7% | -23% | **+8 pts** | 90 |
| 2007-10 | 2009-03 | -55% | -7% | -8% | **+26 pts** | 50 |
| 2018-09 | 2018-12 | -19% | -5% | -6% | 0 | 8 |
| 2020-02 | 2020-03 | -34% | -10% | -14% | **-5 pts** | 10 |
| 2022-01 | 2022-10 | -25% | -7% | -15% | -4 pts | 24 |
| 2025-02 | 2025-04 | -19% | -3% | -2% | +1 pt | 2 |

The whole edge is the two slow bear markets. The fast ones (1998, 2020) and the choppy one
(2022) cost money: the rule sold after much of the fall and bought back higher. Forced
liquidation does make crashes fast, which is exactly why a 60-day window can't react in time.

Returns in key years:

| | 2000-02 | 2008 | 2020 | 2022 | 2025 |
|---|---|---|---|---|---|
| SPY buy & hold | -37.7% | -36.8% | +18.2% | -18.0% | +17.7% |
| SPY R1 | -24.2% | +0.4% | +7.4% | -17.0% | +17.2% |
| SPY R1 long/short | -25.5% | +33.1% | -7.5% | -20.8% | +11.9% |

The short side made 33% in 2008, then lost it back in rebounds (2020) and even in down years
(2000-02, 2022), where bear-market rallies whipsawed it.

## Now (2026-11-23)
SPY is 5.9% below its close of 60 sessions ago (Aug 28) and 7.3% below its Oct 6 high. R1 went
to cash on the Oct 30 signal (sold at the Oct 31 open). Whether that pays depends on whether
this becomes a slow bear (it would help) or a V-shaped rebound (it would cost).

## Decision
- Don't trade it as a return enhancer. As a pure drawdown limiter it is dominated by the
  12-month rule (fewer trades, more return, similar drawdown). The daily book already holds
  that kind of exposure: the trend sleeve and the vol-managed SPY sleeve.
- Not modeled: taxes on about 5 round trips a year, and no T-bill interest at IBKR below $10k
  (this flatters the rule; holding a T-bill ETF while out would cost commissions).
- This is the 28th-32nd timing rule on the same index across three rounds. The conclusion is
  stable: single-index timing changes the shape of returns (smaller drawdowns, lower CAGR), not
  the risk-adjusted payoff.
