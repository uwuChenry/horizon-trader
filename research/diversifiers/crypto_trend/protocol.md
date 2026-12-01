# Protocol: crypto trend as a diversifier (written 2026-11-24, before running)

**Idea.** Crypto has its own return drivers, and time-series momentum in crypto is strong and
unrelated to stock factors ([Liu & Tsyvinski, *RFS* 2021](https://www.nber.org/papers/w24877);
[Zarattini, Pagani & Barbon 2025, "Catching Crypto Trends"](https://ideas.repec.org/p/chf/rpseri/rp2580.html)).
A long/flat trend rule should keep crypto's upside while sitting out its 70-80% crashes. Those
crashes are also when crypto's correlation with stocks peaks. The roadmap ranked this #6 as
"the most uncorrelated asset we could add".

**Data.** yfinance BTC-USD (from 2014-09-17) and ETH-USD (from 2017-11-09). These are daily
candles ending at 00:00 UTC, which is 19:00-20:00 New York time.

**Signal** (textbook, not tuned): trend score = the share of N in {20, 50, 100, 200} days for
which the close is above its N-day simple moving average, giving 0, 0.25, 0.5, 0.75 or 1.

**Sizing** (the paper's sizing, without leverage): weight = score x min(1, 25% / annualized
90-day volatility of daily returns).

**Timing.** The signal on candle t is traded at the close of candle t+1, a full day's delay.
The weight is reset daily but only traded when it moves more than 10 percentage points from the
current holding (rebalance band).

**Variants (4, fixed now):**
- V1 BTC trend: the rule on BTC.
- V2 BTC+ETH trend: the rule on each coin, half the capital each. Starts 2018-07, when ETH has
  200 days of history.
- C1 BTC buy-and-hold: control.
- C2 BTC buy-and-hold at a 25% vol target, no trend filter: separates the trend effect from
  the sizing effect.

**Costs.** 0.25% of the traded value per side (Alpaca's highest taker tier; IBKR/Paxos is
0.12-0.18% plus spread). Sensitivity, reported only: 0.10% and 0.50%.

**Calendar.** Crypto trades 7 days a week. Each candle's return is assigned to the NYSE
session on or after its date, so weekend returns land on Monday. Correlations are reported
daily and weekly.

**Pass:** umbrella D1-D3 (`../protocol.md`, with amendment 1) for V1 and V2. The controls
can't pass. Also reported: correlation with SPY on SPY's worst 5% of days, and each calendar
year's return.

## Addendum A (2026-11-24, after the main results): trading only when US ETFs trade

A robustness check of V1, not a new pass/fail test. Spot BTC ETFs (IBIT, FBTC) trade only in
NYSE sessions. Same signal and sizing, but a trade can only happen at the close of an NYSE
session. A signal formed on a weekend or holiday candle waits for the next session's close,
and the position earns BTC's 24/7 return in between. The ETF's own tracking costs (0.12-0.25%
a year) are ignored. Reported: V1's stats under this restriction, and IBIT vs BTC-USD daily
return correlation since 2024-01.

## Addendum B (2026-11-24, before running): the paper's own Combo rule

The paper's rules were extracted from its PDF (Zarattini, Pagani & Barbon, Sections 4.1-4.3;
sample 2015-01-01 to 2025-03-19, no transaction costs):
- Donchian channels on closes: Up(n) = max of the last n closes, Down(n) = min, Mid = their
  average.
- Pos(n) = 1 when the close equals Up(n), a new n-day closing high. Pos(n) = 0 when the close
  is <= the trailing stop. Otherwise unchanged. The trailing stop for day t+1 is
  max(stop for day t, Mid(n) at the end of day t), so it never moves down. A new position's
  stop starts at Mid(n) at entry. Long only.
- w(n) = min(25% / 90-day annualized vol, 200%) x Pos(n). Combo = the mean of w(n) over
  n in {5, 10, 20, 30, 60, 90, 150, 250, 360}. Return on day t = w(t-1) x the asset return on
  day t.

Variants:
- **B1 replication:** the paper's timing and 2x cap, no costs. It can't pass; it is compared
  with the paper's Table 1 (Combo: CAGR 30%, vol 17%, Sharpe 1.58, max DD 19%, 2015-01 to
  2025-03).
- **B2 implementable:** this study's conventions (trade at the close of the next candle, 1x
  cap, 10-point band, 0.25% per side), judged on D1-D3.
- Reported for both: **out of sample for the paper (2025-03-20 on)**.
