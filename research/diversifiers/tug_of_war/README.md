# Overnight persistence and intraday reversal in large caps (2026-11-24)

**Verdict: dead. The signal points the way the papers say, but it is too weak and too
expensive.** Among the 200 largest US stocks (point in time, 2021-12 to 2026-11), the 20 names
with the highest 21-day overnight returns beat the 20 lowest by 2.9 bps a night (S1). They
lagged them by 1.4 bps the next day (S2). Together, auction to auction, that is +4.4 bps a day
gross (S3), but with t = 0.88 it is not distinguishable from zero. It was strongly negative in
2022 (-14 bps/day) and positive in 2024-25 (+11 to +20). Trading both auctions every day turns
the book over 8x equity daily, so even 1 bp per fill costs about 20% a year. Net S3 loses 14.8% a
year (Sharpe -0.58), and at zero slippage its Sharpe is still only 0.15. It really is
uncorrelated (0.02 with the book, 0.03 with SPY, 0.00 with ORB), but there's no edge to add.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.tug_of_war` (`diversifiers/tug_of_war.py`).
Data check: Massive's daily open is the 9:30 opening print and its daily close is the official
close, so both are auction prices.

| Strategy | Gross bps/day | Gross t | Net CAGR | Net Sharpe | h1 / h2 | Sharpe @0bp | Sharpe @3bp | Corr book | Tail beta | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| S1 overnight persistence | +2.9 | 0.87 | -6.3% | -0.46 | -1.69 / 0.10 | 0.08 | -1.53 | 0.03 | -0.26 | dead |
| S2 intraday reversal | +1.4 | 0.39 | -9.1% | -0.57 | -1.46 / 0.06 | -0.07 | -1.57 | 0.00 | -0.28 | dead |
| **S3 = S1 + S2 (primary)** | +4.4 | 0.88 | -14.8% | **-0.58** | -1.93 / 0.24 | 0.15 | -2.03 | 0.02 | -0.53 | **dead** |

Net = $15k, $0 commission, 1 bp per auction fill, SEC/FINRA fees, 1%/yr borrow overnight. S3
gross by year (bps/day): 2021 (two weeks) +69, 2022 -14, 2023 -4, 2024 +11, 2025 +20, 2026 +7.
At IBKR Tiered it is hopeless: about 80 orders a day at a $0.35 minimum is roughly $7k a year.

**What it means**
- Overnight demand does persist in large caps in some years, but only by a few bps. Without
  near-zero turnover costs and much more data (Lou-Polk-Skouras use decades of CRSP), it isn't
  a strategy.
- A slower version that trades only one auction per day, or holds weekly, would cut costs but
  also dilute a daily effect. It wasn't pre-registered, so it isn't run here.
