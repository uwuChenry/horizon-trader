# The dividend-month premium, market-neutral (2026-11-24)

**Verdict: dead. In 2022-2026 the 200 largest US stocks earned no premium in the months they
paid dividends.** Predicting payers from last year's ex-dividend months is easy: 93% of
predicted payers paid. But the pre-registered long/short (long predicted payers, short the rest
of the top 200, dividends counted) lost 1.1% a year (Sharpe -0.71, t -1.6). Worse, it wasn't
really a dividend trade. Shorting "everyone else" put the non-payers (growth and tech) in the
short leg, so it was a value-minus-growth bet: -0.52 correlated with QQQ, +12% in 2022, losing
every year since. A **post hoc** within-payers check (long this month's payers, short payers
paying in other months) removes that confound. Its correlation with QQQ is -0.01, and the gross
spread is -11 bps a month (t -0.6). So there is no dividend-month effect to harvest either way,
and the post hoc version loses 3.2% a year after its full monthly turnover.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.dividend_month`. Dividends come from yfinance for
the 359 tickers ever in the point-in-time top 200. 16 symbols yfinance no longer knows (renamed
or delisted: ABC, ATVI, BK, DFS, EA, FI, HES, MMC, PXD, SGEN, SQ, TWTR, VMW, WBA, WBD, XLNX)
are excluded, a small survivorship gap.

| | Pre-registered (payers vs rest) | Post hoc (payers vs other payers) |
|---|---|---|
| Net CAGR / Sharpe / t | -1.1% / -0.71 / -1.56 | -3.2% / -1.49 / -3.29 |
| Halves (Sharpe) | -0.07 / -1.34 | -0.68 / -2.16 |
| Gross spread | | -11 bps/month (t -0.61) |
| Corr QQQ / book | -0.52 / -0.36 | -0.01 / -0.03 |
| With 30% withholding on longs' dividends | Sharpe -0.98 | |
| Names | 50 long, 146 short | |
| By year | 2022 +12.1%, 2023 -5.8%, 2024 -1.9%, 2025 -3.6%, 2026 -4.8% | |

**What it means**
- Hartzmark & Solomon's premium (41 bps a month, 1927-2011) isn't visible in today's mega caps,
  where dividend-seeking demand is a small share of flows. This adds to the earnings premium,
  EAR drift and insider buys: event-calendar premia in the top 200 have all been about zero in
  2021-26.
- Design lesson, recorded so it isn't repeated: a "long event stocks / short the rest" book
  inherits whatever style separates the two groups. The control has to be the same kind of
  stock.
