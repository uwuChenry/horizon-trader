# Protocol: buying fear (VIX, CNN Fear & Greed). Written 2026-11-24, before any results

The owner's idea: "If we buy and hold when VIX goes above a threshold, it's almost certain we'll
be up. The same goes for the Fear & Greed index: buy in extreme fear (below ~17), sell in greed."
When this was written, F&G was 17.0 (2026-11-23) and the AI-hardware selloff was in its seventh
week. So the question is being asked during exactly the conditions it is about.

## Data
- SPY, dividend-adjusted, yfinance (from 1993-01-29). ^VIX close, yfinance (from 1990).
- Cash earns the 13-week T-bill (^IRX / 100 / 252 per day).
- CNN Fear & Greed: CNN's endpoint refuses scripts, so the source is the public archive
  github.com/whit3rabbit/fear-greed-data (`fear-greed.csv`, commit 96b89d61, 2026-11-24),
  2011-01-03 onward. Values before CNN's own chart history are reconstructed by that project and
  can't be checked against CNN. The row for the current (unfinished) day is dropped.

## Timing
A signal from the close of day t trades at SPY's open on t+1. VIX settles at 16:15 ET, after
SPY's 16:00 close, so same-close fills would be lookahead. Forward returns run from open t+1
to open t+1+h.

## Test A: is it "almost certain" to be up? (event study, VIX)
- Thresholds X in {20, 25, 30, 35, 40, 50}; horizons h in {21, 63, 126, 252} trading days.
- **Day-based:** every day with VIX close > X gives SPY's forward total return. Report N, % up,
  mean, median, 5th percentile and worst. Compare with all days (unconditional).
- **Episode-based:** an episode starts at the first close above X after 63+ trading days
  without one. Overlapping days from one crisis aren't independent, so the episode count is
  the honest sample size. Report the win rate with a Wilson 95% interval and list each
  episode for X = 30 and 40.
- The claim holds if the 12-month episode win rate is >= 90% with a Wilson lower bound above
  the unconditional 12-month win rate. Otherwise "almost certain" is not supported, even if the
  average is higher.
- The same table for F&G < E (E in {25, 17, 10}), 2011 onward.

## Test B: trading rules vs buy-and-hold
5 bps per side and cash at T-bills. Positions are 0 or 100% SPY.
- **V-hold:** long for H days after any VIX close > X (a new close above X restarts the
  clock). X in {25, 30, 40}, H in {126, 252}. 6 rules.
- **V-band:** enter on a VIX close > X, exit on a close < Y. (X, Y) in {(25, 15), (30, 20),
  (40, 25)}. 3 rules.
- **F&G band** (the owner's rule): enter on F&G close < E, exit on close > G.
  E in {25, 17, 10}, G in {55, 75}. 6 rules.

Report for each rule: CAGR, Sharpe (excess of T-bills), max drawdown, time in the market,
round trips, % profitable round trips, and the result per half (VIX 1993-2009 / 2010-2026;
F&G 2011-2018 / 2019-2026).

Benchmarks:
- SPY buy-and-hold.
- An exposure-matched mix: SPY at the rule's average exposure plus T-bills, rebalanced daily.
  This separates timing skill from simply being in the market less.

**Pass rule:** Sharpe above SPY buy-and-hold in both halves, AND CAGR above the
exposure-matched mix over the full period. 15 rules are tested, so one marginal pass is weak
evidence.
