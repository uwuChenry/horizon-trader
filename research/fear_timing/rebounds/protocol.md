# Protocol: rebound signals, QQQ, and sizing instead of switching. Written 2026-11-24, before any results

The owner's questions after [round 3](../lookback60/README.md):
1. What about QQQ, which moves faster than SPY?
2. What signals does a rebound give off?
3. Can we avoid most of a drawdown and still catch most of the rebound?
4. How does this relate to "momentum"?
5. Can combining signals raise the Sharpe?

Rounds 1-3 tested 32 single-index timing rules, all with on/off switching. This round asks a
different question: does sizing (holding partial exposure during transitions) beat switching?
The candidates come from the literature, with their published parameters.

## Data
- Nasdaq-100 index (^NDX) from 1985-10 and the S&P 500 index (^GSPC) from 1950, price only.
  Index dividends are missing: about 1%/yr for NDX, 2-5%/yr for the S&P before 1990. That
  biases slightly toward rules that hold less, since they lose less of the missing dividend.
- ETF check: QQQ (from 1999) and SPY (from 1993), dividend-adjusted.
- ^VIX from 1990; T-bills (^IRX) for cash.
- Execution: a signal at the close of t trades at the close of t+1 (index opens before the
  1990s are unreliable). 5 bps per unit of weight traded.

## Part A: what does a rebound look like? (event study, no trading)
Episodes: drawdowns from a closing high of 15% or more (S&P 500, 1950+) and 20% or more
(Nasdaq-100, 1986+). A signal is armed once the drawdown reaches -10%. Its first firing after
that (the condition turning true) counts, any time before the index regains its peak.

- A1 Fast trend turns up: 20-day return > 0.
- A2 Bounce: close 10% or more above the lowest close since the peak.
- A3 Volatility calming: 20-day realized volatility at or below 2/3 of its highest value since
  the peak.
- A4 Back above the 50-day average.
- A5 (S&P, 1990+) VIX 25% or more below its highest close since the peak.

- A0 (reference: round 3's re-entry) 60-day return turns positive.
- **States (descriptive):** at each month end, classify the market by the signs of its 12-month
  and 1-month returns: bull (+,+), correction (+,-), bear (-,-), rebound (-,+). Report the
  share of months in each state and the next month's mean return, volatility and hit rate.

Per signal, report:
- the share of first firings that came after the final bottom;
- the median further fall after firing;
- the median share of the trough-to-recovery rebound captured by buying at the first firing,
  as log(recovery / price at firing) / log(recovery / trough);
- the median number of firings (false starts) per episode.

## Part B: sizing rules (weights 0-1, never short, never levered)
- B0 buy & hold.
- B1 60-day in/out (round 3, daily).
- B2 12-month in/out (time-series momentum; monthly, at month-end closes).
- B3 Volatility-managed: weight = min(1, 0.15^2 / annualized 21-day realized variance),
  monthly. These are the repo's `position_volmanaged` defaults, from
  [Moreira & Muir 2017](https://doi.org/10.1111/jofi.12513).
- B4 Fast/slow blend: weight = 0.5 x [12-month return > 0] + 0.5 x [1-month return > 0],
  monthly. The intermediate-speed momentum of
  [Goulding, Harvey & Mazzoleni 2023](https://doi.org/10.1016/j.jfineco.2023.05.007):
  half exposure in "correction" and "rebound" states.
- B5 Blend x vol-managed: B4 x B3, monthly.
- B6 60-day x vol-managed: the owner's rule (B1) x B3's weight.

Report for Nasdaq-100 (main), QQQ, S&P 500 and SPY: CAGR, Sharpe (excess of T-bills), max
drawdown, average exposure, turnover. Also, over each Nasdaq-100 drawdown of 20% or more:
the share of the peak-to-trough loss avoided and the share of the trough-to-recovery gain
captured. This answers question 3 directly.

## Pass rule (fixed in advance)
A rule passes if:
1. its Sharpe beats buy-and-hold in both Nasdaq-100 halves (1986-2005 / 2006-2026), and
2. its Sharpe beats buy-and-hold on QQQ, the S&P 500 (1950+) and SPY over their full periods.

Requiring agreement across markets is the guard against picking the best of many rules.
Including this round, about 38 timing rules have now been tried on US indices, so a single
pass is still weak evidence.
