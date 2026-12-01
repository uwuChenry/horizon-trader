# Protocol: do sell-side rating changes and price targets predict returns?

Written 2026-11-30, after downloading the data (counts and rating words only) and **before any
return was computed**. Code: `src/horizon_trader/analysts/` (`archive.py` downloads,
`event_study.py` tests).

## Data
- Analyst actions: Yahoo Finance `upgradeDowngradeHistory` via yfinance, one row per action
  (firm, from/to grade, action up/down/init/main/reit, new and prior price target).
  Timestamps are UTC epochs, converted to New York time. Targets are in the share units of
  the issue date (not split-adjusted), so they're compared with Massive's unadjusted close
  of that day and converted with the same split factor as the prices.
- Universe: the point-in-time top 200 by market cap (Massive month-end caps, one share class
  per CIK). An action counts only if its company was in the top 200 at the **last month-end
  before** the action. Actions from 2021-12-01 to the end of the data.
- Prices: Massive daily bars, split-adjusted, price only. Companies that changed symbol (FISV
  to FI, SQ to XYZ, BK to BNY, ABC to COR, MMC to MRSH, GOLD to B) are spliced by CIK where the
  old symbol stops trading; the new symbol's earlier prices (another security: BNY was a muni
  fund) are never used.
- Coverage at download: 344 of 353 companies. Missing: ATVI, DFS, HES, PXD, SGEN, TWTR, VMW,
  WBA, XLNX (all acquired; Yahoo has no history for dead symbols).

## Timing
- A follower acts at the **next regular open after the timestamp**: a pre-market note (most
  are 06:00-09:30 ET) trades that day's open; a note during the session or after the close
  trades the next day's open; a weekend note trades Monday.
- **Reaction** (what a follower mostly can't get): from the last close before the timestamp
  to the entry open.
- **Drift** (what a follower gets): from the entry open to the close 1, 5, 20 and 60 trading
  days later (day 1 = the entry day's close).

## Benchmarks
- Main: the equal-weight point-in-time top 200 of the same month-end, bought at the same open
  and held to the same close (a stock-selection signal is judged against its own universe).
- Also shown: SPY over the same window.
- t-stats are clustered by entry week (events in the same week share a market move).
- Events: one per (company, entry day, kind). Several firms upgrading the same name the same
  day count once.

## Pre-registered tests (pass/fail)
1. **Upgrades** (action `up`): mean 20-day drift minus the equal-weight universe > 0 with
   clustered t > 2.
2. **Downgrades** (action `down`): mean 20-day drift minus the equal-weight universe < 0 with
   clustered t < -2.
3. **Price-target upside**: at each month-end, for each top-200 company with targets from at
   least 3 firms issued in the prior 365 days (each firm's latest; only actions dated before
   the month-end day), consensus = median target, upside = consensus / close - 1. Sort into
   quintiles; hold each equal-weighted until the next month-end (gross, close to close).
   Formations start 2022-11-30: Massive prices on this machine begin 2021-11-15, and a target
   can only be put in today's share units (and sanity-checked against the price) if its issue
   day has a price, so the first full 365-day window ends in Nov 2022. A target whose ratio to
   the issue-day close is outside 0.2-5 is treated as a data error and dropped.
   Pass if the top quintile (most upside) minus the bottom quintile has a mean monthly return
   > 0 with t > 2 **and** the top quintile beats the equal-weight universe of companies with a
   consensus.

Prior expectation from the literature (Womack 1996; Barber, Lehavy, McNichols & Trueman 2001;
Bradshaw, Brown & Huang 2013; Engelberg, McLean & Pontiff 2020): most of the move is in the
reaction; post-publication drift in large caps is small, longer after downgrades than after
upgrades; target upside does not predict returns, or predicts them the wrong way.

## Descriptive only (no pass/fail)
- Other horizons (1, 5, 60 days), the reaction, and upgrades/downgrades by the rating they
  move to.
- Initiations by rating; target raises and cuts that come with no rating change.
- By year (stability).
- Price-target hit rate: for targets with 252 trading days of data after them, the share
  where the close 252 days later is at or past the target, and the share where any close in
  those 252 days touches it; mean implied upside vs mean realized 12-month return.
- Do targets chase the price: share of target changes that are raises, by the stock's return
  over the 20 trading days before.
- Ratings distribution (each firm's latest rating per company, last 365 days).
- **Luck baseline** (for the "this Seeking Alpha author is up 40% this year" question):
  random 5- and 10-stock equal-weight portfolios of the 2025-12-31 top 200, held to the
  latest close: how many beat 40% with no skill at all.

## Known biases
- Survivorship: 9 acquired companies are missing; none of the top 200 failed in this window.
- Yahoo's timestamps are publication times, which can trail the bank's release to clients,
  so the "reaction" may include moves before the timestamp's open.
- Meta is missing from the universe from Nov 2021 to May 2022 (no FB row in the cached market
  caps).
- Five years, mostly a bull market led by a few mega-caps. Three tests: a t of 2 on any one is
  weak evidence.
