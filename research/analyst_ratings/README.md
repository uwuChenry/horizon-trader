# Wall Street analysts: do rating changes and price targets predict returns?

**Verdict: the information is in the overnight jump, which a follower can't get.** Upgrades
jump +1.6% vs SPY and downgrades -1.9% (t about 15) between the last close and the first open
after the note. After that, on the point-in-time top 200 (Dec 2021 to Nov 2026, 31,482 events
from Yahoo):
- **Upgrades** drift a further **+0.76%** vs the equal-weight top 200 over 20 days (t 2.84),
  so pre-registered test 1 **passes**. Every event type together drifts +0.21%, though, so
  only ~0.5% is specific to upgrades. The median is +0.39% and 52% of upgrades beat the
  universe.
- **Downgrades** don't keep falling: **+0.35%** over 20 days (wrong sign, test 2 **fails**).
  Downgrades to sell rebound +1.1%.
- **Consensus target upside** doesn't predict returns: the most-upside quintile beats the
  least-upside one by +0.42%/month, t 0.51 (test 3 **fails**), and has a lower Sharpe than
  the equal-weight universe.
- **Price targets** were met 40% of the time 12 months later and touched 66% of the time
  within the year. Bradshaw, Brown & Huang (2013) found 38% and 64% on 2000-2009 data.
- **Targets chase the price:** after a stock rose most over the prior 20 days, 90% of target
  changes are raises; after it fell most, 23% are.
- **Sell ratings didn't predict:** stocks with a sell-rated target rose +19.3% in the next 12
  months on average, vs +18.9% for buy-rated ones.

Rules were written before any return was computed (`protocol.md`). Status **inconclusive**:
the upgrade drift is real enough to pass, but ~0.5% per 20-day hold is about what Tiered
minimums and spreads cost on the $100-500 positions a $5k account would hold. Nothing here
is worth building.

## Data and method
- **Analyst actions:** Yahoo Finance `upgradeDowngradeHistory` via yfinance
  (`analysts/archive.py`): 131,857 actions on 344 of the 353 companies ever in the top 200.
  Missing: 9 acquired names (ATVI, DFS, HES, PXD, SGEN, TWTR, VMW, WBA, XLNX), because Yahoo
  has nothing for dead symbols.
  - Timestamps are UTC epochs: most land 06:00-09:30 ET, as pre-market notes should.
  - Targets are in the share units of their day (NVDA ~$1,200 in May 2024, ~$140 after the
    split), so they're put in today's units with Massive's split factor of the issue day.
    54 of 76,783 priced targets were outside 0.2-5x the price and dropped.
- **Universe:** an action counts only if its company was in the top 200 by market cap at
  the last month-end before it. Renamed companies (FISV to FI, SQ to XYZ, BK to BNY, ABC to
  COR, MMC to MRSH, GOLD to B) are spliced by CIK. The new symbol's earlier security (BNY
  was a muni fund) never leaks in; a test checks this.
- **Timing:** a follower buys at the first regular open after the timestamp: a pre-market
  note that morning, an in-session or evening note the next day.
  - **Reaction** = last close before the note to that open.
  - **Drift** = that open to the close 1, 5, 20 and 60 trading days later, minus the
    equal-weight top 200 of the same month-end over the same window.
  - t-stats cluster by entry week. One event per company, day and kind.

## 1. Rating changes

| event | n | reaction vs SPY | 20d drift vs EW | t | median | beat EW | 60d vs EW |
|---|---|---|---|---|---|---|---|
| upgrade | 2,188 | **+1.61%** (t 15.2) | **+0.76%** | 2.84 | +0.39% | 52% | +0.77% (t 1.99) |
| . to buy | 1,892 | +1.71% | +0.83% | 2.82 | +0.55% | 53% | +0.85% |
| . to hold | 294 | +0.97% | +0.39% | -0.04 | -0.29% | 47% | +0.20% |
| downgrade | 2,022 | **-1.86%** (t -13.7) | **+0.35%** | 2.81 | +0.13% | 51% | +0.38% |
| . to hold | 1,676 | -1.81% | +0.22% | 2.03 | +0.10% | 51% | +0.19% |
| . to sell | 315 | -2.27% | +1.08% | 2.51 | +0.62% | 53% | +1.39% |
| initiation, buy | 1,300 | +0.45% | +0.22% | 0.83 | +0.17% | 51% | +0.23% |
| initiation, hold | 699 | -0.11% | -0.56% | -1.69 | -0.63% | 46% | +0.64% |
| initiation, sell | 93 | -1.11% | +0.98% | 0.54 | +1.23% | 54% | +0.98% |
| target raise, same rating | 15,288 | +0.42% | +0.11% | 0.22 | -0.13% | 49% | +0.06% |
| target cut, same rating | 9,892 | -0.53% | +0.26% | -0.77 | +0.08% | 50% | +0.47% |

- **Pre-registered tests 1-2:** upgrades +0.76% at t 2.84, **PASS**; downgrades +0.35% at
  t 2.81, the wrong sign, **FAIL**.
- 20-day windows of events in neighbouring weeks overlap, so the weekly t is somewhat
  generous. Clustered by month instead (added after the results): upgrades t 3.08,
  downgrades 1.69.
- **Baseline** (added after): all 31,482 events together drift +0.21% vs EW over 20 days
  (median -0.01%). Stocks that get analyst news beat the equal-weight top 200 slightly in
  this sample, so the upgrade-specific part is about +0.5%.
- **By year:** upgrade 20-day drift +0.91% (2022), +0.40%, +0.50%, +0.43%, +1.77% (2026,
  the only year with t > 2). Downgrades: +0.08%, +0.76%, +0.34%, -0.60%, +1.51%. The sign is
  steady for upgrades, but each year alone is noise.
- **Cost check, not run as a backtest:** about 1.7 upgrades a day, each held 20 days, means
  ~35 positions open at once, ~$140 each at $5k. A $0.35 minimum each way is 0.5% of that
  before spread. Fewer, larger positions mean sampling the events, and the edge is a +0.4%
  median with a fat right tail.

## 2. Price targets

**Test 3: consensus upside quintiles.** Each month-end from Nov 2022, consensus = the
median of each firm's latest target from the prior 365 days, with at least 3 firms (194
names a month). Holdings are equal weight, gross, to the next month-end (48 months).

| portfolio | CAGR | mean / month | vs EW covered | Sharpe (rf 0) | max DD |
|---|---|---|---|---|---|
| Q1, least upside (median ceiling +1.5%) | 9.8% | 0.90% | -0.18% | 0.63 | -21% |
| Q2 | 15.0% | 1.25% | +0.17% | 1.11 | -16% |
| Q3 | 12.2% | 1.03% | -0.04% | 0.96 | -16% |
| Q4 | 10.1% | 0.88% | -0.20% | 0.79 | -22% |
| Q5, most upside (median floor +21%) | 15.1% | 1.32% | +0.24% | 0.84 | -20% |
| EW, names with a consensus | 12.8% | 1.07% | 0 | 1.00 | -17% |
| EW, all top 200 | 12.7% | 1.07% | -0.01% | 1.00 | -17% |

Q5 - Q1: +0.42%/month, t 0.51; Q5 beat Q1 in 58% of months. **FAIL.** The quintiles aren't
monotonic (Q2 is about as good as Q5). Q5's higher return comes with more volatility: its
Sharpe is below the universe's.

**Did targets come true?** These are targets issued Dec 2021 to Nov 2025, with a year of
prices after each. "Hit" = the close 252 days later is at or past the target. "Touched" = any
close within that year reached it.

| rating | targets | above price | implied (mean) | realized 12m (mean / median) | hit at 12m | touched |
|---|---|---|---|---|---|---|
| all | 38,852 | 90% | +16.0% | +17.6% / +9.5% | 40% | 66% |
| buy | 27,012 | 99% | +21.7% | +18.9% / +10.5% | 39% | 61% |
| hold | 10,618 | 74% | +4.9% | +14.3% / +6.9% | 45% | 80% |
| sell | 1,222 | 12% | -14.9% | +19.3% / +8.5% | 20% | 53% |

- The mean realized return beats the mean implied upside only because 2022-2026 was a bull
  market led by a few huge winners. The median stock made 9.5% against a 14.7% median target.
- The sell-rated names did as well as the buy-rated ones.

**Do targets follow the price?** Target changes on top-200 names, grouped by the stock's
return vs SPY over the 20 trading days before:

| prior 20 days vs SPY | changes | median move | % raises | mean target change |
|---|---|---|---|---|
| Q1, fell most | 8,288 | -10.7% | 23% | -7.0% |
| Q2 | 8,287 | -3.7% | 48% | -0.7% |
| Q3 | 8,288 | +0.8% | 68% | +3.5% |
| Q4 | 8,290 | +5.3% | 81% | +6.7% |
| Q5, rose most | 8,285 | +13.2% | 90% | +14.9% |

**Ratings mix:** each firm's latest rating per top-200 company over the prior year.
- Dec 2022: 64% buy, 32% hold, 3.9% sell (median 15 firms per company).
- Nov 2026: 71% buy, 26% hold, 2.7% sell (18 firms).

## 3. "This Seeking Alpha pick is up 40% this year": skill or luck?

Pre-registered as descriptive (the "luck baseline"); the extra pool and the momentum row were
added after the results. Random equal-weight portfolios of the 2025-12-31 top 200 were bought
at that close and held to 2026-11-27. SPY made +6.8% over that span (max DD -11.5%) and the
equal-weight top 200 +9.4%.

| stocks picked at random | from the top 200: share above +40% | from its 40 most volatile names |
|---|---|---|
| 1 | 9.9% | 22.4% |
| 5 | 2.1% | 9.7% |
| 10 | 0.2% | 2.4% |
| 20 | 0.0% | 0.0% |

- A diversified random large-cap portfolio almost never makes 40% this year. A concentrated
  bet on volatile themes does it about one time in ten with no skill at all.
- Seeking Alpha has thousands of contributors, and the ones you hear about are the winners.
- **The date of the claim matters more than the picker.** A plain 12-1 momentum top 10 of the
  top 200, re-formed monthly (added after the results, gross), was **+131% on 2026-06-22**
  and is **+19.9% now**, after a -53.5% drawdown in the July and Oct-Nov AI-hardware selloffs.
  The same mechanical screen reads "+131% YTD" in June and "+20% YTD" in November.
  - "Bought early and avoided the crash" describes momentum plus timing luck.
  - To tell which, you'd need every pick with its date and exit, compared with a factor
    benchmark, not a YTD number.

**Seeking Alpha's own products** (not tested here; their history isn't public):
- **Alpha Picks** (from July 2022) buys two stocks a month. A pick needs a Strong Buy *quant
  rating* (a factor score: momentum, EPS revisions, growth, profitability, value) for at least
  75 days, plus market cap and price floors
  ([review](https://www.wallstreetsurvivor.com/alpha-picks-review/)).
  - Seeking Alpha's portfolio-method figure: +393% vs +95% for the market from July 2022 to
    Sep 2, 2026, about 47%/yr vs 17%/yr, as reported by that review. It's unaudited and not
    risk-adjusted.
  - Our own mechanical 12-1 momentum top 10 of the point-in-time 200 largest made **45%
    CAGR** over Oct 2022 to Sep 2026, with beta 1.61 and a -40% drawdown
    (`research/winners_momentum/`).
  - So the headline is about what a factor screen earned in a momentum boom. The real
    question is the alpha after momentum and beta, which isn't published.
- **Quant ratings:** a University of Kentucky study, reported by Seeking Alpha itself, finds
  equal-weight CAPM alpha rising from -1.17% for Strong Sell to +0.81% for Strong Buy
  ([Seeking Alpha write-up](https://seekingalpha.com/article/4683185-university-of-kentucky-study-finds-seeking-alpha-quant-ratings-beat-the-market-sa-quant)).
  The full paper wasn't found, so this isn't verified.
- **Crowd articles** (as opposed to the quant score) have peer-reviewed support:
  - Chen, De, Hu & Hwang (2014) found that the tone of Seeking Alpha articles and comments
    predicts returns and earnings surprises
    ([RFS](https://doi.org/10.1093/rfs/hhu001)).
  - Pei, Anand & Huan (2024) report +0.68%/month Fama-French 3-factor alpha
    ([summary](https://alphaarchitect.com/seeking-alphas-recommendations/)).
  - Both are averages over thousands of articles, which is different from one author's
    hot streak.

## Caveats
- **Survivorship:** 9 acquired companies are missing. None of the top 200 failed in the window.
- **Timestamps** are Yahoo's publication times, which can trail the bank's release to clients.
  Any move before the timestamp counts in the reaction, not the drift, so the drift isn't
  flattered.
- **Meta** is missing from the universe Nov 2021 to May 2022 (no FB row in the cached
  market caps).
- **Sample:** five years, one bull market with an AI-hardware boom, three tests. The upgrade
  pass (t 2.8-3.1) clears a 3-test Bonferroni bar, but only just.
- Yahoo is a free source and its history may be incomplete. Coverage grows over time (NVDA:
  85 actions in 2022, 204 in 2024).

## Literature
- [Womack (1996)](https://doi.org/10.1111/j.1540-6261.1996.tb05203.x): reactions of +3% /
  -4.7% to new buys / sells, drift longer after sells. Here: smaller reactions, and no drift
  after sells.
- [Barber, Lehavy, McNichols & Trueman (2001)](https://doi.org/10.1111/0022-1082.00336):
  consensus-rating portfolios earn ~4%/yr gross with daily rebalancing, gone after costs.
- [Jegadeesh, Kim, Krische & Lee (2004)](https://doi.org/10.1111/j.1540-6261.2004.00660.x):
  rating changes predict, levels don't; analysts favour glamour stocks.
- [Bradshaw, Brown & Huang (2013)](https://doi.org/10.1007/s11142-012-9216-5): targets met 38%
  at 12 months, 64% at some point, and no persistent skill differences across analysts.
- [Engelberg, McLean & Pontiff (2020)](https://doi.org/10.1016/j.jacceco.2019.101249):
  ratings and targets lean against known anomalies.

## Reproduce
```bash
uv run python -m horizon_trader.analysts.archive          # Yahoo history, ~2 min (resumable)
uv run python -m horizon_trader.analysts.event_study --save   # ~20 s; tables -> tables/*.csv
```
