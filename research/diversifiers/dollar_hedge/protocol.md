# Protocol: hedging the book's dollar exposure with UUP (written 2026-11-24, before running)

**Why.** The [ETF benchmark](../etf_benchmark/README.md) found UUP (long US dollar index
futures) earns almost nothing (Sharpe 0.14, t 0.6) but is -0.27 correlated with the book, and
adding it lifted the book's Sharpe from 0.73 to 0.88. **This follow-up is motivated by that
result, so it is not independent evidence.** It tests the structural explanation instead of
the fitted weight: the book holds EFA, EEM, GLD and DBC, which are all anti-dollar, so the book
has a negative dollar beta. Hedging a known exposure is standard currency-overlay practice. It
needs the beta to be stable, not UUP to earn a return.

**Rule.**
- **H1 rolling beta hedge (PRIMARY):** at each month-end, estimate the book's beta to UUP
  from the trailing 126 sessions of daily returns. Hold h = clip(-beta, 0, 1) of equity in UUP
  for the next month. The hedge only goes long the dollar, at most 1x. Trades at the next open.
- Costs: 5 bps per side on traded UUP. Margin interest at T-bill + 1.5% on the part of
  (book gross + h) above 1. Book gross is taken as 0.9 (the sleeves' 90% allocation;
  conservative, since the book often holds less).

**Books.** `book` (V3 minus RSI(2), the recommended book) and, as a robustness check of the
mechanism, `book_live` (the four-sleeve book in settings.yaml). Both run 2008-2026 at $15k and
$0 commission.

**Pass (all required):**
1. The hedged book's excess Sharpe beats the unhedged book in both halves of 2008-2026, for
   **both** books.
2. Max drawdown is no worse than the unhedged book's by more than 2 percentage points.
3. The estimated beta is negative in at least 75% of month-ends (the exposure is structural,
   not a fitted accident).

Also reported: the yearly mean hedge ratio and the hedged-minus-unhedged return by year, so
the dollar-rally years and the dollar-decline years are both visible.
