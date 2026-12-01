# Protocol: 60-day trend filter, long or cash. Written 2026-11-24, before any results

An idea from online, brought by the owner: "If today's price is positive relative to the last
60 days, buy or hold; if negative, sell. No shorting. The goal is to dodge the big drawdowns,
because selloffs are fast (forced liquidation)."

This is round 3 of the timing work ([fear](../README.md), [fear + momentum](../momentum/README.md)).
Round 2 already tested the 20-day, 200-day and 12-month versions (long/flat), so this is rule
28 on the same index. It gets the same bar, judged with that count in mind.

## Rules (signal at the close of t, trade at the next open, 5 bps per side, cash earns T-bills)
- **R1 (60-day return):** long if SPY's close > its close 60 trading days earlier, else cash.
- **R2 (60-day average):** long if SPY's close > its 60-day simple moving average, else cash.
- Main test: SPY, 1993-2026. Robustness check, decided now: the same two rules on QQQ
  (1999-2026). QQQ fell 83% in 2000-02, the case where a trend filter looks best.
- **Lookback curve** (R1 with 20, 40, 60, 90, 120, 200, 252 days), reported only to see
  whether 60 is special or sits on a smooth curve. Not used to pick anything.

## Pass rules
1. **Return:** Sharpe (excess of T-bills) above buy-and-hold in both halves (1993-2009 /
   2010-2026), AND CAGR above SPY held at the same average exposure plus T-bills.
2. **The owner's goal, drawdowns:** max drawdown no more than 60% of buy-and-hold's in both
   halves, while CAGR stays within 2 points/yr of buy-and-hold over the full period.

## Addendum (2026-11-24, after the long/cash results, before any short result)
The owner asked whether shorting adds an edge. R1 and R2 on SPY and QQQ are run long/short
(short instead of cash). Shorts pay -SPY plus T-bills minus 0.30%/yr borrow, as in
[round 2](../momentum/protocol.md). The pass rules are the same. These rows were added after
the long/cash results were seen, so they are labelled as an addendum.

## Diagnostics (the "fast selloff" claim)
- SPY's 20 worst and 20 best days since 1993, and the worst and best 1% of days: how many came
  while R1 / R2 were already out of the market?
- Each SPY drawdown of 15% or more (closes): its depth, how far down SPY was from the peak
  when the rule sold, and how SPY's price at re-entry compared with the exit price.
- Round trips, share of losing round trips, trades per year.
