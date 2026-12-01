# Rebound signals, QQQ, and sizing instead of switching (2026-11-24)

**Verdict: no rule avoids most of a drawdown and also catches most of the rebound.**
Across 8 Nasdaq-100 bear markets since 1986, each rule's share of the fall avoided plus its
share of the rebound captured comes to about 100% or less. You trade one for the other.
Rebound signals fire before the real bottom more often than after. On the S&P 500 since 1950,
only 27-53% of first signals came after the low, the median further fall was 10-17%, and in
2000-02 and 2008 the market fell another 50-80% after the first signal. Two rules passed the
pre-registered test across Nasdaq-100, QQQ, S&P 500 and SPY: **volatility-managed sizing**
(the repo's existing sleeve rule) and the 12-month trend rule. Both pass narrowly: one leg each
is a tie. The clearest result is vol-managed QQQ since 2000: 9.5%/yr, Sharpe 0.63, -20% max
drawdown, versus QQQ's 7.9%, 0.35, -81%. The owner's 60-day rule fails on the Nasdaq-100 too.
Stacking signals (blend x vol, 60-day x vol) cut drawdowns to about -20% but lowered the
Sharpe: extra filters mostly remove exposure.

Rules written first: [protocol.md](protocol.md). Code: `src/horizon_trader/macro/rebound.py`
(tests: `tests/test_rebound.py`). Earlier rounds: [fear](../README.md),
[fear + momentum](../momentum/README.md), [60-day filter](../lookback60/README.md).

## 1. QQQ / Nasdaq-100: does a faster market suit the 60-day rule?
No. Nasdaq-100 crashes are faster too, so the lag hurts just as much. The rule also traded 11.7
times a year.

| Nasdaq-100, 1986-2026 | CAGR | Sharpe | 1986-2005 / 2006-2026 | Max DD | Avg exposure |
|---|---|---|---|---|---|
| Buy & hold | 14.0% | 0.52 | 0.43 / 0.63 | -83% | 100% |
| 60-day in/out | 11.0% | 0.54 | 0.52 / 0.57 | -50% | 69% |
| 12-month in/out | 14.0% | 0.58 | 0.53 / 0.64 | -47% | 83% |
| **Vol-managed** | 10.8% | **0.61** | 0.48 / **0.73** | **-30%** | 63% |
| Fast/slow blend | 11.0% | 0.51 | 0.42 / 0.63 | -51% | 72% |
| Blend x vol | 8.0% | 0.48 | 0.35 / 0.59 | -22% | 51% |
| 60-day x vol | 9.0% | 0.55 | 0.49 / 0.60 | -22% | 49% |

Full-period Sharpe on the other markets:

| Rule | QQQ (2000-04+) | S&P 500 (1951+) | SPY (1994+) | Passes? |
|---|---|---|---|---|
| Buy & hold | 0.35 | 0.288 | 0.50 | |
| 60-day in/out | 0.40 | 0.29 | 0.42 | no |
| 12-month in/out | 0.50 | 0.31 | 0.61 | **yes** (Nasdaq-100 2nd half 0.643 vs 0.631: a tie) |
| Vol-managed | **0.63** | 0.292 | 0.55 | **yes** (S&P 1951+ 0.292 vs 0.288: a tie) |
| Fast/slow blend | 0.43 | 0.33 | 0.58 | no (Nasdaq-100) |
| Blend x vol | 0.50 | 0.32 | 0.55 | no (Nasdaq-100) |
| 60-day x vol | 0.56 | 0.28 | 0.44 | no |

QQQ's window starts at the 2000 peak, which flatters every defensive rule. The Nasdaq-100 from
1986 includes the 1995-2000 run-up, and there the gain shrinks to 0.61 vs 0.52.

## 2. What does a rebound look like?
First firing of each signal after the index is 10% or more below its high. The question is
whether the bottom was already in at that point.

| S&P 500, 15 drawdowns of 15%+ since 1950 | First firing after the low | Median further fall | Worst further fall | Median share of rebound captured | Median firings per episode |
|---|---|---|---|---|---|
| 60-day return > 0 (round 3's re-entry) | 40% | -17% | -54% | 28% | 6 |
| 20-day return > 0 | 27% | -14% | -55% | 38% | 11 |
| 10% off the low | **53%** | **-10%** | -52% | **55%** | 5 |
| Volatility down a third from its peak | 33% | -15% | -54% | 40% | 4 |
| Back above the 50-day average | 40% | -16% | -55% | 32% | 6 |
| VIX 25% off its high (1990+, 8 episodes) | 25% | -12% | -54% | 41% | 5 |

On the Nasdaq-100 (8 drawdowns of 20%+), the 60-day and 50-day signals came after the low 5
times in 8, with a median further fall of only 2-4%. But after the 2000 peak, every signal
fired early and the index then fell another 77-81%. That one case is why the median looks
good and the risk does not.

Market states ([Goulding, Harvey & Mazzoleni 2023](https://doi.org/10.1016/j.jfineco.2023.05.007);
signs of the 12-month and 1-month return at each month end):

| State | S&P: share of months | next month mean / vol | Nasdaq-100: share | next month mean / vol |
|---|---|---|---|---|
| Bull (+,+) | 48% | +0.78% / 3.2% | 53% | +1.24% / 5.2% |
| Correction (+,-) | 26% | +0.88% / 4.7% | 30% | +1.89% / 7.4% |
| Bear (-,-) | 14% | +0.38% / 5.8% | 10% | +0.42% / 10.0% |
| Rebound (-,+) | 12% | +0.58% / 4.6% | 8% | +0.84% / 8.7% |

Answer: a "rebound" state (long-term down, last month up) is followed by a rise 62-64% of the
time. But volatility is still 1.5-1.7x a bull market's, so the return per unit of risk is about
half. Dips inside an uptrend (corrections) have been fine to hold. The bad state is the bear,
mainly because of its volatility, not because returns turn negative. That is exactly what
volatility-managed sizing exploits.

## 3. Avoid the fall and keep the rebound: the tradeoff
Medians over the 8 finished Nasdaq-100 drawdowns of 20%+ (1987, 1990, 1998, 2000-02, 2018,
2020, 2022, 2025):

| Rule | Fall avoided | Rebound captured | Sum |
|---|---|---|---|
| Buy & hold | 0% | 100% | 100% |
| 60-day in/out | 49% | 31% | 80% |
| 12-month in/out | 0% | 64% | 64% |
| **Vol-managed** | 51% | 52% | **103%** |
| Fast/slow blend | 40% | 52% | 92% |
| Blend x vol | 71% | 30% | 101% |
| 60-day x vol | 80% | 26% | 106% |

Switching rules based on price (60-day, 12-month) land below 100%. They give back part of the
rebound because they need the price to recover before buying again, and that costs more than
they save on the way down. Rules sized by volatility land at about 100%. Volatility drops
quickly once the panic ends, often before the price trend turns, so they re-risk earlier.
None gets "most of both". In 2020 every rule captured 4-14% of the rebound, because the
V-shape was faster than any signal.

## 4. How this relates to "momentum"
- The 60-day rule is **time-series momentum**: an asset judged against its own past. It
  agrees with the 12-month version on 72% of days, and their daily returns correlate 0.69. It
  is a faster, noisier version of the same signal, and it has 15x the trading.
- The momentum in this repo's books (`position_momentum` ETF rotation, the momentum top 10)
  is mostly **cross-sectional**: buying the past winners relative to everything else, while
  staying invested. It doesn't time the market. Its known failure is the same one seen here:
  **momentum crashes** happen in sharp rebounds after bear markets, when the beaten-down losers
  rip ([Daniel & Moskowitz 2016](https://doi.org/10.1016/j.jfineco.2015.12.002); 2009 is the
  classic case). So both kinds of momentum are weakest at turning points.
- Vol-managed sizing is not momentum. It uses no price direction, which is why it combines
  usefully with trend in the daily book.

## 5. Combinations
Multiplying signals (blend x vol, 60-day x vol) gave the smallest drawdowns (-22% on the
Nasdaq-100, -16% to -20% elsewhere) but lower Sharpe than vol-managed alone on the Nasdaq-100
and SPY. Each filter cuts exposure in its own false alarms, and the false alarms don't line up,
so you end up out of the market more often than you avoid real losses. The textbook
intermediate-speed blend did not beat buy-and-hold on the Nasdaq-100 (0.51 vs 0.52).

## Now (2026-11-23)
The Nasdaq-100 is 14.3% below its high. Current weights: 60-day rule out (0%), 12-month rule
in (100%), blend 50%, vol-managed 44% (set at the October close; it resets at November's
close).

## Caveats
- 8 Nasdaq-100 and 15 S&P episodes. 2000-02 dominates the Nasdaq-100 numbers: vol-managed
  avoided 83% of that fall.
- Index data excludes dividends (a slight bias toward the rules that hold less). The ETF
  checks (QQQ, SPY) include them.
- About 38 timing rules have now been tried on US indices across four rounds. The two passes
  are marginal on one leg each, and both are textbook rules with published parameters, not
  tuned here.

## Decision and next step
- Price-based switching (60-day, fast/slow, the combinations) is dead.
- The robust finding is the one the book already uses: **size by volatility**. On the
  Nasdaq-100 and QQQ the gain over buy-and-hold is larger than on the S&P. A natural candidate
  is a vol-managed **QQQ** sleeve next to (or instead of) vol-managed SPY. It needs no new code
  (`vol_managed` takes `symbol`). It should go through `config/experiments/` +
  `backtest.run` + the `robustness` grid. Watch the whole-share issue: one QQQ share is about
  $600, so a 20% sleeve at $5k is 1-2 shares.
