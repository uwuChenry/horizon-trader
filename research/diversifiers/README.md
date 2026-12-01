# Diversifiers: strategies uncorrelated with the book (started 2026-11-24, ongoing)

**Verdict so far: 23 studies. Two candidates (month-end Treasuries; the FOMC bond window,
promoted by the owner after the re-score), two inconclusive (the dollar hedge, BTC trend),
nineteen dead.** The book is mostly equity
beta (0.80 correlated with SPY, 0.84 with QQQ), so only stock-uncorrelated sleeves can raise
the combined Sharpe. Almost every published *equity or ETF anomaly* tested here decayed after
publication: rebalancing front-running, the auction cycle, earnings premium and drift, dividend
months, insider buys, ETF trend, and BTC's Donchian trend. What survived is **predictable flows
and announcement risk in Treasuries**:
- IEF in each month's last 2 sessions (index rebalancing) earns +15 bps a month out of sample
  (t 2.7).
- IEF in the 3 sessions around FOMC statements earns +21 bps per window out of sample (t 1.8).

Both are uncorrelated with the book (0.02-0.08), and together with a UUP hedge of the book's
dollar exposure they lift its 2008-26 Sharpe from 0.76 to 1.02 at a smaller drawdown.

**Re-scored 2026-11-24 under three scoring fixes** ([rescore/README.md](rescore/README.md)):
D2 is one-sided, D1 charges financing only on deployed capital, and D3 charges the overlay's
borrowing. Two variants change status. The FOMC window now passes every rule (t 2.35). The
re-score's cap would have kept it at inconclusive; **the owner promoted it to candidate**
(2026-11-24). Weekly reversal becomes inconclusive by the rules but stays dead in the
write-up. The month-end candidate holds.

Shared rules, written before any candidate ran: [protocol.md](protocol.md). D1 = net edge in
both halves; D2 = correlation with the book <= 0.3 (one-sided since amendment 1) and tail beta
<= 0.3; D3 = adding it at half the book's volatility, with the weight fixed on the first half,
lifts the book's Sharpe in both halves. A pass with t >= 2 is a candidate, 1 <= t < 2 is
inconclusive, t < 1 is dead. Code: `src/horizon_trader/diversifiers/` (reference streams in
`streams.py`, rules in `evaluate.py`, a long/short backtester in `sim.py`, tests in
`tests/test_diversifiers.py`). Reference: $15k, $0 commission, book = V3 minus RSI(2).

| Study | Idea | Own Sharpe (t) | Corr book | Adds to book? | Status |
|---|---|---|---|---|---|
| [month_end_treasuries](month_end_treasuries/README.md) | IEF in each month's last 2 sessions (index rebalancing) | 0.76 (3.7); out of sample +15.3 bps/month (t 2.7), placebo -0.3; same bump in AGG/BND/LQD/TIP, scales with duration; checked on raw prices | 0.02, tail beta 0.01 | 0.81/0.65 -> 1.12/0.72 (overlay financed; 1.15/0.80 before) | **candidate** (needs fills < ~3 bps) |
| [fomc_bonds](fomc_bonds/README.md) | IEF only in the 3 sessions around scheduled FOMC statements | 0.08 as registered; re-scored 0.60/0.47 by half, t 2.35 (passes every rule); +20.8 bps/window out of sample (t 1.8); positive in all 6 blocks; placebo +3.6 bps | 0.08, tail beta 0.00 | 0.81/0.65 -> 0.98/0.75 (overlay financed) | **candidate** (owner-promoted over the re-score's cap; 2025-26 flat; SPY in the same windows: dead) |
| [crypto_trend](crypto_trend/README.md) | long/flat BTC trend, 25% vol target; plus the paper's Donchian Combo | 1.30 (4.4), but 2.41 -> 1.43 -> 0.68 -> 0.29 by block; the paper's rule -0.01 in 2020-26, negative after 2025-03 | 0.11 | 0.70/0.49 -> 1.49/0.63; 2021+ stack unchanged | inconclusive (downgraded) |
| [dollar_hedge](dollar_hedge/README.md) | hedge the book's negative dollar beta with UUP | hedge P&L t 0.3 | (hedge) | 0.76 -> 0.83, all after 2017 | inconclusive (failed by 0.003) |
| [st_reversal](st_reversal/README.md) | weekly reversal, top-200 large caps, within industry | 0.40 (0.9); next liquidity tier negative 2024-26 | 0.10, tail beta -1.1 | 0.25/0.55 -> 0.65/0.60 | dead (a 2022-only payoff; inconclusive by the rules after the re-score, t 1.2) |
| [etf_benchmark](etf_benchmark/README.md) | buy DBMF/KMLM/BTAL/MNA/TAIL/RPAR/UUP... | best: DBMF 0.55 (1.5) | DBMF 0.37 | UUP only, as a hedge | dead |
| [rebalancing_frontrun](rebalancing_frontrun/README.md) | front-run 60/40 rebalancing (NBER 2025) | -0.32; -0.99 gross after the paper's sample | 0.08 | no | dead |
| [etf_cta](etf_cta/README.md) | trend on currency/commodity/bond ETFs | -0.13 to -0.29 | 0.06-0.10 | no | dead |
| [tug_of_war](tug_of_war/README.md) | overnight persistence / intraday reversal | -0.58 net (gross t 0.9) | 0.02 | no | dead |
| [earnings_premium](earnings_premium/README.md) | hold into predicted earnings dates, SPY-hedged | -0.32 | 0.04 | no | dead |
| [treasury_auctions](treasury_auctions/README.md) | Treasury auction cycle in IEF/TLT | 0.10; TLT gap 97 -> 46 -> 8 bps | 0.02 | no | dead |
| [cross_asset_noise](cross_asset_noise/README.md) | QQQ-noise intraday momentum on TLT/GLD | -0.35 | -0.06 | no | dead |
| [xs_etf_momentum](xs_etf_momentum/README.md) | market-neutral 12-1 momentum, sector and country ETFs | -0.12 / -0.53 (t -2.3) | 0.08-0.20 (0.5 with winners) | no | dead |
| [ear_drift](ear_drift/README.md) | post-earnings drift by announcement return, top 200 | -0.54 (no drift either way) | -0.09 | no | dead |
| [insider_buys](insider_buys/README.md) | Form 4 cluster buys / large officer buys, SPY-hedged | -0.21 (event mean -0.58%, t -0.7) | 0.05 | no | dead |
| [fx_carry](fx_carry/README.md) | G10 carry via CurrencyShares ETFs | -0.24 | 0.30 (0.59 with SPY) | no | dead |
| [dividend_month](dividend_month/README.md) | long predicted dividend payers, short the rest (top 200) | -0.71; payers vs payers -11 bps/month | -0.36 (value vs growth) | no | dead |
| [overnight_assets](overnight_assets/README.md) | hold GLD (TLT, IEF) only close to open | 0.31 (0.69 before costs); GLD's return is all overnight | 0.27 | no | dead (costs) |
| [vix_carry](vix_carry/README.md) | short VIX futures (SVXY) only in contango | 0.55 (2.1) | 0.54, tail beta 2.7 | no | dead (D2) |
| [fx_month_end](fx_month_end/README.md) | UUP against month-to-date US-vs-foreign equity performance, last 2 sessions | -0.64 (signed -0.2 bps/month since 2015) | 0.01 | no | dead |
| [nfp_bonds](nfp_bonds/README.md) | IEF on jobs-report days (the macro-announcement premium) | -0.60; release days no better than placebo | 0.02 | no | dead (so the FOMC effect is Fed-specific) |
| [refunding_bonds](refunding_bonds/README.md) | IEF on the session before Treasury's borrowing estimates (Wang & Zhao 2024) | replicates (+15.7 bps, t 3.7, 2002-23) but 57 of 97 sessions are month-end; the 40 new ones +4.2 bps (t 0.75) | -0.01 | calendar 0.86 -> 0.84 | dead (it's mostly the month-end effect) |

**Multiple-testing count:** 23 studies, 67 pre-registered variants (plus 1 post hoc check and the amendment-2 re-scoring) run (11 funds, 4 crypto
plus 2 US-session checks plus 3 Donchian, 3 rebalancing plus 4 reported, 4 CTA, 3 tug of war, 3 reversal plus
2 tier-2, 2 earnings plus 1 hindsight, 4 auctions, 6 cross-asset sleeves, 2 hedged books, 2 ETF
momentum, 1 EAR drift, 3 insider, 2 FX carry, 1 dividend month, 3 overnight, 1 VIX carry, 3 FOMC plus 2 mechanism checks, 3 month-end plus 5 mechanism checks, 1 pre-refunding). At this count, a single t ~ 2 result is roughly what chance alone would
produce.

## What to do with it (owner's call)

- **Treasury calendar sleeve (month-end plus FOMC windows, both candidates):** hold 1x IEF on
  about 45 sessions a year, with MOC entries and exits. `diversifiers.treasury_calendar` prints the
  dates; the first is a buy at the close on 2026-11-25. **The forward test is frozen**
  ([treasury_forward](treasury_forward/README.md), 2026-11-24). It is scored from official
  closes against placebo windows. A component is killed at 12 months if it is at or below its
  placebo; passing needs 24 months. It
  needs cheap fills (under about 3 bps a side), and the account must have margin room: next to
  a ~0.9x book, 1x IEF uses most of Reg T's 2x overnight limit.
- **Dollar hedge:** a mechanical risk reducer for the book's non-US legs (EFA, EEM, GLD, DBC).
  It matters more if risk parity becomes core. It helped only after 2017.
- **BTC trend:** the edge has faded to about zero since 2021, so a paper sleeve would be a check
  on the decay, not a source of return.
- **Lessons for the next round:** published anomalies on liquid equities and ETFs decayed in
  every case tested. What held up is flows forced by benchmarks (bond index month-end) and
  central-bank communication (FOMC windows). "Long event stocks, short the rest" inherits style
  bets, and calendar sleeves must not be charged the T-bill rate on idle days (amendment 2).


## Re-scored under amendments 1-3 (owner's request, 2026-11-24)

All 44 verdict-bearing variants were rebuilt and scored again with each sleeve's own financing,
in [rescore/README.md](rescore/README.md):
- **D1** charges long exposure x (T-bill + 1.5%), or nothing for dollar-neutral books.
- **D3** adds the candidate net of that same charge (amendment 3). Before, it added the raw
  return, so the overlay's borrowing was free.

Two variants change status:
- **The FOMC window now passes every rule** (t 2.35). The pre-registered cap would keep it at
  inconclusive; the owner promoted it to candidate after seeing the re-score.
- **Weekly within-industry reversal** becomes inconclusive by the rules. It stays dead in the
  write-up, on its failed next-tier replication.

Month-end Treasuries is still the only candidate (0.81/0.65 -> 1.12/0.72 with overlay
financing). The book itself holds about 22% idle cash. Measured against the book with that
cash in T-bills, the results are in the same README.

## Combined: what the leads add (not a test)

`uv run python -m horizon_trader.diversifiers.combined` ([combined.csv](combined.csv)).
Same-account overlays, added daily, financing charged where the overlay borrows:
- **FOMC window:** 1x equity in IEF for the 3 sessions around each statement. Reg T leaves
  about 1x of room next to a ~0.9x book. Margin interest at T-bill + 1.5% while held.
- **Dollar hedge:** h = -beta in UUP each month, with margin interest.
- **BTC trend:** the fixed budget, k = 0.18, about 5% of capital in BTC on average, ETF-level
  costs.
- **Pessimistic rows:** BTC trend's mean is cut to its 2024-26 level and the hedge's mean P&L
  is set to zero.

| Portfolio | 2008-26 Sharpe (h1 / h2) | 2015-26 Sharpe | 2021-26 Sharpe | CAGR 2008-26 | Max DD 2008-26 |
|---|---|---|---|---|---|
| Book (V3 minus RSI(2)) | 0.76 (0.90 / 0.63) | 0.59 | 0.38 | 8.1% | -12.0% |
| + dollar hedge | 0.83 (0.90 / 0.77) | 0.69 | 0.53 | 8.4% | -11.4% |
| + FOMC IEF window | 0.85 (1.00 / 0.72) | 0.66 | 0.48 | 9.4% | -12.0% |
| + Treasury calendar (FOMC or month-end, 1x IEF) | 0.95 (1.17 / 0.75) | 0.69 | 0.55 | 10.6% | -13.1% |
| **+ Treasury calendar + dollar hedge** | **1.02 (1.18 / 0.88)** | 0.80 | 0.70 | 10.9% | -10.3% |
| + FOMC + hedge + BTC trend (BTC margin-financed since the re-score) | | 1.23 | 0.72 | | |
| Stack: book + ORB + QQQ noise (2021+) | | | 1.68 | | |
| **Stack + Treasury calendar + dollar hedge** | | | **1.82** | | |

The Treasury calendar sleeve plus the dollar hedge add about 0.26 to the book's Sharpe over 18
years (better in both halves), without relying on BTC's fading edge. CAGR rises 2.8 points
(8.1% -> 10.9%) and the worst drawdown is smaller. The Treasury calendar holds 1x IEF on about
44 sessions a year, margin-financed. Note: the pessimistic BTC haircut subtracts the full-sample minus
2024-26 mean gap, which would count the decay twice in the 2021-26 column, so it isn't shown
there.
