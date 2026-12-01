# Hedging the book's dollar exposure with UUP (2026-11-24)

**Verdict: fails the pre-registered test by 0.003 Sharpe. Inconclusive: helpful since 2017,
neutral before.** The book's beta to the dollar (UUP) was negative at 89% of month-ends (83%
for the live book). That is structural: EFA, EEM, GLD and DBC all fall when the dollar rises.
Hedging it each month with h = -beta of equity in UUP (mean 0.37), with margin interest
charged on the extra exposure, raised the V3 book's Sharpe from 0.76 to 0.83 and the live
book's from 0.67 to 0.74. Volatility fell 5% and drawdowns were the same or smaller. **All of
the gain is in 2017-26** (0.63 -> 0.77 and 0.50 -> 0.62). In 2008-17 the V3 book went from
0.904 to 0.901, so criterion 1 (better in both halves for both books) fails. The live book
passed both halves. Added to the 2021+ stack, the hedge raises its Sharpe from 1.72 to 1.79.

Rules written first: [protocol.md](protocol.md). This follow-up was motivated by the
[ETF benchmark](../etf_benchmark/README.md)'s UUP result, so it is not independent evidence.
Code: `uv run python -m horizon_trader.diversifiers.dollar_hedge`.

| Book | Sharpe un -> hedged | 2008-17 | 2017-26 | CAGR | Vol | Max DD | Beta < 0 | Mean h | Pass 1 / 2 / 3 |
|---|---|---|---|---|---|---|---|---|---|
| V3 book (recommended) | 0.76 -> **0.83** | 0.904 -> 0.901 | 0.63 -> 0.77 | 8.1% -> 8.4% | 8.9% -> 8.5% | -12.0% -> -11.4% | 89% | 0.37 | **no** / yes / yes |
| Live book (settings.yaml) | 0.67 -> **0.74** | 0.86 -> 0.87 | 0.50 -> 0.62 | 6.7% -> 7.0% | 8.0% -> 7.7% | -11.2% -> -11.4% | 83% | 0.29 | yes / yes / yes |

The hedge's own P&L is +0.2-0.3% a year (t 0.3-0.5): no edge. The gain comes from lower
variance. **By year** (V3 book, hedged minus unhedged): it helped in dollar rallies (2008
+2.3%, 2018 +2.5%, 2021 +4.5%, 2024 +3.8%, 2026 +5.5%) and cost in dollar declines (2010
-4.0%, 2012 -2.3%, 2017 -1.7%, 2020 -4.0%, 2025 -3.5%). Full table: [yearly.csv](yearly.csv).

**What it means**
- The exposure is real and the hedge works as a hedge. It lowers risk without costing return.
  Whether that raises the Sharpe depends on the dollar not falling for years at a stretch. In
  2008-2017 the hedge's gains and losses cancelled out.
- It is cheap to run: one monthly UUP trade, with mean margin borrowing of about 0.3x at
  T-bill + 1.5%. A simpler route is to hold the hedge inside the 10% cash reserve, which
  avoids the interest.
- **Owner's call:** it's a modest, mechanical risk reducer for the international, gold and
  commodity legs, not an alpha. It fits best if risk parity (heavy in EFA/EEM/GLD/DBC) becomes
  core.
