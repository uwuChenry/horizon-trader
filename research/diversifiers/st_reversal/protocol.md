# Protocol: short-term reversal in large caps, market-neutral (written 2026-11-24, before running)

**Idea.** Last week's losers beat last week's winners next week, because liquidity providers
are paid to absorb one-sided trading. Sources:
- [Jegadeesh, *JF* 1990](https://doi.org/10.1111/j.1540-6261.1990.tb05110.x);
  [Lehmann, *QJE* 1990](https://doi.org/10.2307/2937816).
- [Da, Liu & Schaumburg, *Management Science* 2014, "A Closer Look at the Short-Term Return
  Reversal"](https://doi.org/10.1287/mnsc.2013.1766): the reversal is strongest within
  industries, while across industries returns tend to continue.
- In this repo, the alpha study found 1-week reversal at t ~ 1.95 (2010-2023, today's ~100 large
  caps, survivorship-biased), killed by IBKR minimum commissions at $5k.

At $0 commission with auction fills, cost is no longer decisive. Reversal also tends to be
negatively correlated with momentum, which is the book's main engine and the winners sleeve.

**Data and universe.** Massive daily bars 2021-11 to 2026-11, split-adjusted, price only. The
200 largest US common stocks by market cap at the previous month-end, point in time.
Industries are 2-digit SIC codes from SEC EDGAR submissions; a stock with no SIC forms its own
group.

**Strategies (fixed):**
- **R1 weekly raw (PRIMARY):** on each week's last session, rank the universe by its 5-session
  return. Long the bottom 20 and short the top 20, equal weight, 1x per side. Trade at the
  next session's open (MOO) and hold for the week.
- **R2 weekly within-industry:** the same, but ranking on the 5-session return minus the
  equal-weight mean of the stock's 2-digit SIC group in the universe. Groups with fewer than 3
  members use the universe mean.
- **R3 monthly raw:** the 21-session return, month-end formation, held a month (classic
  Jegadeesh).

**Costs.** $15k, $0 commission. 1 bp slippage per side on traded notional (opening auction),
SEC/FINRA on sells, 1%/yr borrow on the short leg. Sensitivity: 0 and 5 bps.

**Pass.** Umbrella D1-D3 on **R1**. R2 and R3 are reported. If one of them would pass while
R1 fails, it is a post hoc lead that needs forward data. Also reported: correlation with the
`winners` stream (expected negative) and gross bps per week.

## Addendum A (2026-11-24, after the main results): out-of-universe check

Written after seeing that R2 is the lead, and before running this check. The same R1 and R2
rules, unchanged, on the **next tier of stocks: ranks 301-600 by 21-session average dollar
volume at each month-end**, point in time, same period. Amended before running: market caps
were only fetched for the 300 most-traded names each month, so a cap-ranked 201-500 universe
doesn't exist in the data. A liquidity-ranked tier also suits a liquidity premium. Hypothesis: if weekly reversal is a liquidity premium, it is at least as large in
these less liquid names. Costs: 2 bps per side (wider spreads than the top 200), borrow 1%/yr.
Pass: R2 net Sharpe > 0 in both halves, with gross t >= 2. This check can support the lead,
but it can't make it a candidate. The period is the same, so it isn't independent in time.
