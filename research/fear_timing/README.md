# Buying fear: VIX spikes and CNN Fear & Greed as timing signals (2026-11-24)

**Verdict: "buy when VIX is high or Fear & Greed is in extreme fear and you'll almost certainly
be up" is not supported. All 15 pre-registered in/out rules lose to buying and holding SPY.**
A year after the first VIX close above 30, SPY was up in 13 of 19 episodes (68%). Over the same
period SPY was up a year later on 82% of all days. Every loss came in the 2000-02 and 2008 bear
markets, plus late 2021. Fear & Greed below 17 was followed by a gain in 16 of 18 episodes
(89%), but buying SPY on any day from 2011 on was also up a year later 89% of the time, and that
sample contains no 2008-style bear market. Fear is a somewhat better-than-average time to own
stocks: 11 of 15 rules beat SPY held at the same average exposure. But selling at "greed" and
sitting in T-bills gives up more than the timing gains. The owner's rule (buy below 17, sell
above 55) made 5.1%/yr, Sharpe 0.35, versus SPY's 13.5% and 0.76 over 2011-2026.

**Round 2** ([momentum/](momentum/README.md)) combined fear with momentum, long and short: 0 of 12
rules pass, and shorting made every rule worse. **Round 3** ([lookback60/](lookback60/README.md))
tested the 60-day trend filter, long/cash and long/short. It halves the drawdown at a 2.2
pt/yr cost, is too slow for fast crashes, and 60 days is a lucky spike on the lookback curve.
**Round 4** ([rebounds/](rebounds/README.md)): rebound signals usually fire before the low, and
no rule both avoids most of the fall and keeps most of the rebound. Vol-managed sizing (and the
12-month rule) pass across Nasdaq-100/QQQ/S&P/SPY, narrowly.

Rules were written before any result: [protocol.md](protocol.md). Code:
`src/horizon_trader/macro/fear_timing.py`, tests in `tests/test_fear_timing.py`.

## Data and timing
- SPY dividend-adjusted (yfinance) 1993-01-29 to 2026-11-23, ^VIX close, 13-week T-bill (^IRX)
  for cash.
- CNN Fear & Greed ([CNN page](https://edition.cnn.com/markets/fear-and-greed)): CNN's own
  endpoint refuses scripts, so the history comes from the public archive
  [whit3rabbit/fear-greed-data](https://github.com/whit3rabbit/fear-greed-data)
  (`fear-greed.csv`, commit 96b89d61), 2011-01-03 onward. Values from before CNN's own chart
  history are the archive's reconstruction and can't be verified. Saved at
  `data:fear_greed/whit3rabbit_fear-greed.csv`.
- A signal at the close of day t trades at SPY's open on t+1. VIX settles at 16:15 ET, after
  SPY's close. Rules pay 5 bps per side.

## Test A: how often is SPY up afterwards?
Forward SPY total return from the next open. An **episode** is the first close past the
threshold after 63+ trading days without one: days inside one crisis aren't independent bets.

| Condition | Episodes | Up after 6m | Up after 12m | Wilson 95% (12m) | Worst 12m | Up after 12m, all signal days |
|---|---|---|---|---|---|---|
| All days 1993+ | - | 76% | **82%** | - | -47% | - |
| VIX > 20 | 21 | 95% | 95% | 77-99% | -14% | 71% |
| VIX > 25 | 22 | 73% | 81% | 60-92% | -28% | 78% |
| VIX > 30 | 20 | 75% | **68%** | 46-85% | -19% | 88% |
| VIX > 35 | 15 | 87% | 80% | 55-93% | -15% | 94% |
| VIX > 40 | 10 | 90% | 80% | 49-94% | -15% | 97% |
| VIX > 50 | 3 | 67% | 100% | 44-100% | +1% | 100% |
| All days 2011+ | - | 82% | **89%** | - | -19% | - |
| F&G < 25 | 19 | 94% | 94% | 73-99% | -6% | 89% |
| F&G < 17 | 20 | 89% | 89% | 67-97% | -6% | 95% |
| F&G < 10 | 12 | 83% | 91% | 62-98% | -3% | 96% |

No threshold meets the claim ("12-month episode win rate >= 90% with the lower bound above
the unconditional rate").

**Signal-day numbers overstate the evidence.** "97% of VIX > 40 days were up a year later"
counts the 207 days. Those days come from 10 episodes, mostly the bottoms of 2008 and 2020. By
the time VIX had been above 40 for weeks, the crash had already happened, and nobody knew which
day would be the last. The first day you could act on was up 8 times in 10.

**Where buying fear failed** (first VIX close above 30, SPY from the next open):

| Date | VIX | 6m | 12m | Worst point within 12m |
|---|---|---|---|---|
| 2000-04-14 | 33.5 | +2% | -9% | -21% |
| 2000-10-12 | 30.5 | -11% | -19% | -28% |
| 2001-09-07 | 31.0 | +10% | -16% | -26% |
| 2007-08-15 | 30.7 | -3% | -5% | -13% |
| 2008-09-15 | 31.7 | -33% | -7% | -43% |
| 2021-12-01 | 31.1 | -8% | -9% | -21% |

The first VIX close above 40 in 2008 (Sep 29) was followed by -30% at 6 months and a -41% low.
In a slow bear market (2000-02), high VIX kept arriving and buying it kept losing. The F&G
sample (2011-2026) has no such period, which is why its win rates look so high. Its
unconditional rate is high too (89%).

## Test B: trading rules vs buy-and-hold
Positions are 0 or 100% SPY. "Matched mix" = SPY at the rule's average exposure plus T-bills:
the return of being in the market as often, with no timing.

| Rule | CAGR | Sharpe | Max DD | In market | Round trips (won) | Matched mix CAGR | Sharpe halves |
|---|---|---|---|---|---|---|---|
| **SPY buy & hold 1993-2026** | **10.6%** | **0.50** | -55% | 100% | | | 0.29 / 0.77 |
| VIX>25 hold 6m | 6.3% | 0.30 | -61% | 60% | 10 (80%) | 7.7% | 0.01 / 0.66 |
| VIX>25 hold 12m | 7.3% | 0.35 | -57% | 69% | 6 (100%) | 8.4% | 0.04 / 0.71 |
| VIX>30 hold 6m | 7.2% | 0.36 | -55% | 45% | 15 (80%) | 6.5% | 0.10 / 0.70 |
| VIX>30 hold 12m | 6.7% | 0.32 | -57% | 60% | 8 (88%) | 7.7% | 0.08 / 0.62 |
| VIX>40 hold 6m | 6.6% | 0.38 | -41% | 19% | 9 (89%) | 4.2% | 0.25 / 0.57 |
| VIX>40 hold 12m | 7.7% | 0.44 | -41% | 31% | 8 (100%) | 5.4% | 0.19 / 0.77 |
| VIX>25 until <15 | 6.2% | 0.30 | -57% | 48% | 17 (94%) | 6.7% | 0.04 / 0.64 |
| VIX>30 until <20 | 7.7% | 0.42 | -46% | 23% | 24 (88%) | 4.7% | 0.31 / 0.61 |
| VIX>40 until <25 | 4.7% | 0.26 | -41% | 7% | 11 (82%) | 3.2% | 0.18 / 0.38 |
| **SPY buy & hold 2011-2026** | **13.5%** | **0.76** | -32% | 100% | | | 0.76 / 0.77 |
| F&G<25 until >55 | 6.7% | 0.45 | -27% | 33% | 31 (77%) | 5.7% | 0.36 / 0.52 |
| F&G<25 until >75 | 8.9% | 0.56 | -27% | 58% | 18 (94%) | 8.7% | 0.51 / 0.60 |
| F&G<17 until >55 (owner's rule) | 5.1% | 0.35 | -26% | 23% | 21 (76%) | 4.5% | 0.22 / 0.48 |
| F&G<17 until >75 | 8.0% | 0.52 | -26% | 48% | 14 (93%) | 7.6% | 0.37 / 0.64 |
| F&G<10 until >55 | 4.5% | 0.32 | -24% | 18% | 12 (83%) | 3.9% | 0.06 / 0.58 |
| F&G<10 until >75 | 7.2% | 0.49 | -22% | 39% | 10 (90%) | 6.5% | 0.13 / 0.79 |

Pass rule: Sharpe above buy-and-hold in both halves AND CAGR above the matched mix. **0 of 15
pass.**

What the table says:
- Round trips win 76-100% of the time, and that is what makes these rules feel like they work.
  The cost doesn't show up as losing trades. It's the bull market missed while in cash:
  "greed" (F&G > 55) usually arrives in the first months of a recovery, and markets stay
  greedy for long stretches.
- Fear is a better-than-average time to own stocks: 11 of 15 rules beat their matched mix, all
  six F&G rules by 0.2-0.9 pts/yr and VIX>30 until <20 by 3 pts. That edge is far smaller than
  the return of the days spent out.
- No rule avoids the big drawdowns. The VIX rules bought into 2008 and rode -41% to -61%,
  versus -55% buy-and-hold. The F&G rules' -22% to -27% versus -32% comes from being in cash
  70% of the time, not from timing.

## Now (2026-11-23)
VIX closed at 35.9 on Nov 20, the first close above 30 since March (a new episode), and 26.6 on
Nov 23. F&G is 17.0. F&G first fell below 25 on Oct 16, and SPY has dropped as much as 10%
since. That is exactly the "already in extreme fear and still falling" path the table warns
about. History gives a positive average from here, not a near-certainty, and nothing about
timing.

## Caveats
- About 10-20 independent episodes per threshold. The Wilson intervals are wide, and 2008 and
  2000-02 decide much of the VIX result.
- F&G covers 2011-2026 only, with one real bear market (2022). Its high win rates are partly
  the period: SPY was up a year later on 89% of all days.
- Thresholds near today's value (17) and the "exit at greed" rule come from the owner, not a
  paper. Not modeled: US dividend withholding, taxes on 10-31 round trips (they would hurt the
  rules more than buy-and-hold).
- Untested follow-up idea: hold SPY always and add a modest extra slice (e.g. 1.0x -> 1.3x) in
  fear. That keeps the fear premium without paying for time out of the market. It would need its
  own protocol.

## Reproduce
```bash
uv run python -m horizon_trader.macro.fear_timing [--save]   # ~10 s; --save writes the CSVs here
```
Evidence: [event_study.csv](event_study.csv) (every threshold x horizon), [episodes.csv](episodes.csv)
(each episode's forward returns and worst point), [rules.csv](rules.csv).
