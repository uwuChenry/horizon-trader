# Short-term reversal in large caps, market-neutral (2026-11-24)

> **Re-scored 2026-11-24** ([../rescore/README.md](../rescore/README.md)): as a dollar-neutral
> book, R2 is no longer charged T-bills. It passes D1-D3 at t 1.16, so it is "inconclusive" by
> the rules. The verdict stays **dead**: the payoff is one year (2022), and the pre-registered
> next-tier check fails in 2024-26 under the same scoring.

**Verdict: dead. Weekly reversal has the right shape for a diversifier, but it amounts to one
stress year (2022). The follow-up on the next tier of stocks didn't support it (addendum
below).** Among the 200 largest US stocks (point in time, 2021-12 to
2026-11), buying last week's 20 biggest losers and shorting the 20 biggest winners (R1)
grossed 26 bps a week (t 1.0). Net of 1 bp per auction fill and borrow, that is 6.4% a year at
Sharpe 0.22 (t 0.5). The within-industry version (R2, ranking on the return minus the stock's
2-digit SIC group mean) is better: 30 bps a week gross (t 1.6), 11% a year net, Sharpe 0.40 (t
0.9). Both are uncorrelated with the book (0.07-0.10) and *gain* on the book's worst days
(tail beta -1.1 to -1.2). Both clear D1-D3, and R2 nudges the 2021+ stack from 1.70 to 1.71. But
five years isn't enough to tell an edge this size from zero, and almost all of it came from
2021-22. Monthly reversal (R3) lost money (Sharpe -0.50).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.st_reversal` (`diversifiers/st_reversal.py`).
SIC codes come from SEC EDGAR submissions for all 353 CIKs ever in the top 200.

| Strategy | Gross bps/period | Gross t | Net CAGR | Net Sharpe | t | h1 / h2 | @0bp / @5bp | Turnover/yr | Corr book | Tail beta | Corr winners | Book -> +cand (h1, h2) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **R1 weekly raw (primary)** | 25.8 / week | 1.02 | 6.4% | 0.22 | 0.50 | 0.43 / 0.07 | 0.29 / -0.03 | 180x | 0.07 | -1.19 | 0.05 | 0.25/0.55 -> 0.48/0.56 | dead (t < 1) |
| R2 weekly within-industry | 30.4 / week | 1.59 | 11.0% | 0.40 | 0.90 | 0.80 / 0.12 | 0.49 / 0.08 | 178x | 0.10 | -1.06 | 0.05 | 0.25/0.55 -> 0.65/0.60 | dead (t < 1), lead |
| R3 monthly raw | -83 / month | -0.71 | -14.9% | -0.50 | -1.10 | -0.02 / -0.84 | -0.49 / -0.56 | 43x | -0.01 | 0.05 | -0.14 | 0.14/0.51 -> 0.19/0.12 | dead |

By year (R1 / R2): 2022 +27.6% / +26.6%, 2023 -9.1% / +3.4%, 2024 -2.7% / +6.2%, 2025 +3.5% /
+3.6%, 2026 to date -0.3% / +3.6%.

**What it means**
- Reversal is paid for providing liquidity when others sell in a hurry, so it earns in
  stressed markets (2022) and little in calm ones. That is why its tail beta is so negative.
  It is the profile you want next to a momentum-heavy book, but its calm-market return is
  near zero.
- Industry adjustment helped in every year after 2022, as Da, Liu & Schaumburg find. It was a
  secondary variant, though, so it is a lead, not a result.
- Costs: about 3.5x the book traded each week. At 5 bps per side it is worthless. It needs
  auction (MOO) fills and $0 commission to have a chance. At IBKR Tiered, 40+ orders a week at
  $0.35 is about $750 a year, 5% of $15k.
- **What would settle it:** the 2016-2021 Massive history (the roadmap's Developer-plan
  month) as an untouched sample, or a forward paper test of R2. Combined with the earlier
  2010-2023 alpha result (raw 1-week reversal, t ~ 1.95), there is probably a small real
  premium. Whether it covers real costs is open.

## Addendum A: the next tier of stocks (ranks 301-600 by dollar volume)

Rules fixed before running ([protocol.md](protocol.md), addendum A). Code:
`uv run python -m horizon_trader.diversifiers.st_reversal_tier2`. 2 bps per side. The idea:
a real liquidity premium should be at least as large in less liquid names.

| Strategy | Gross bps/week | Gross t | Net CAGR | Net Sharpe | h1 / h2 | Vol | Tail beta |
|---|---|---|---|---|---|---|---|
| R1 tier 2 raw | 27.7 | 0.89 | 3.1% | 0.16 | 0.94 / **-0.51** | 36% | -1.52 |
| R2 tier 2 within-industry | 34.6 | 1.13 | 7.1% | 0.26 | 1.05 / **-0.42** | 35% | -1.41 |

**Doesn't support the lead.** The gross edge is about the same size (28-35 bps a week), but
just as insignificant. It is negative in the second half (2024-26) and about four times as
volatile. In both universes the reversal profit is essentially 2022. It is a stress-period
payoff, not a steady premium, and five years can't price it. The status stays dead. The only
thing that could revive it is a much longer, untouched sample (2016-2021 Massive, or CRSP).
