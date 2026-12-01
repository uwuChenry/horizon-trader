# Earnings announcement premium, SPY-hedged (2026-11-24)

**Verdict: dead. In 2021-2026 the largest US stocks earned no premium around their earnings
announcements.** Dates were predicted a year ahead from SEC 8-K Item 2.02 filings
(Frazzini-Lamont's 52-week rule), which catches the actual announcement inside the 6-session
window 70% of the time. Holding each stock from 4 sessions before its predicted date through 1
session after, hedged with SPY, gave a mean SPY-adjusted return of -0.08% per window over
4,008 windows (t -0.69). The daily book lost 5.9% a year (Sharpe -0.32), and the monthly
Frazzini-Lamont long/short lost 0.6% (Sharpe -0.41). Perfect hindsight doesn't help: the same
window around the *actual* 8-K dates lost 17.6% a year. So the problem isn't the date
prediction. On average, large caps have fallen relative to SPY through announcement week in
this sample.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.earnings_premium`
(`diversifiers/earnings_premium.py`). Events: 8-K / 8-K/A filings with Item 2.02 for 343
tickers ever in the point-in-time top 200; a filing accepted at or after 16:00 ET is moved to
the next session.

| Strategy | CAGR | Sharpe | t | h1 / h2 | Max DD | Corr book d / w | Tail beta | Book -> +cand (h1, h2) | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| **E1 daily window, predicted dates (primary)** | -5.9% | -0.32 | -0.72 | -0.38 / -0.28 | -43% | 0.04 / 0.04 | 0.85 | 0.21/0.55 -> 0.09/0.46 | **dead** |
| E2 monthly Frazzini-Lamont | -0.6% | -0.41 | -0.91 | -0.51 / -0.35 | -20% | 0.06 / 0.03 | 0.29 | 0.14/0.51 -> 0.11/0.45 | dead |
| Hindsight: actual 8-K dates (not tradable) | -17.6% | -0.85 | -1.87 | -0.76 / -0.93 | -69% | 0.04 / -0.08 | 0.37 | | reported |

E1 gross of costs: Sharpe -0.16. At 0 bps: -0.21. At 5 bps: -0.50. It holds 19 names on
average and is invested on 99% of days. By year: 2022 -17%, 2023 +14%, 2024 -4%, 2025 -8%,
2026 -20%.

**What it means**
- The classic premium is mostly a small-cap and pre-2000s finding. Among today's mega caps,
  whose results are anticipated and hedged heavily, the announcement period has carried no
  extra return in these five years, and the reaction day has been negative on average.
- With returns this negative, flipping the sign (shorting announcers) would look good, but that
  is a post hoc rule on a 5-year sample, so it wasn't run.
- The roadmap's note stands: the 8-K timestamp is when the results came out, not a calendar
  known in advance. The 52-week rule was right 70% of the time, and better dates wouldn't have
  rescued this.
