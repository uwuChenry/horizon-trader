# Post-earnings drift by announcement return, market-neutral (2026-11-24)

**Verdict: dead. Large caps show no drift after earnings, whichever way they reacted.** Of
3,887 earnings announcements by point-in-time top-200 stocks (8-K Item 2.02, 2021-2026), the
739 with the strongest 2-day reaction relative to SPY returned +0.11% vs SPY over the next 20
sessions (t 0.37). The 752 with the weakest reaction returned +0.10% (t 0.30). There's no
spread, so the market-neutral book lost 9.5% a year on noise and costs (Sharpe -0.54; gross
-0.39) and lost in every year. This confirms [Martineau
(2022)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3111607): in large caps the
earnings news is in the price within a day or two, and [Brandt et al.
(2008)](https://papers.ssrn.com/abstract=909563)'s EAR drift doesn't survive in today's mega
caps.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.ear_drift` (reuses the 8-K event parsing from
[earnings_premium](../earnings_premium/README.md)).

| | Value |
|---|---|
| Net CAGR / Sharpe / t | -9.5% / -0.54 / -1.18 |
| Halves (Sharpe) | -0.34 / -0.72 |
| Gross Sharpe; @0 bp; @5 bp | -0.39; -0.45; -0.69 |
| Names held per side | 12.5 long, 12.6 short |
| Corr book / SPY; tail beta | -0.09 / -0.15; -0.61 |
| By year | 2022 -8.5%, 2023 -1.8%, 2024 -2.9%, 2025 -7.7%, 2026 -22.2% |

Together with [earnings_premium](../earnings_premium/README.md), neither the run-up into
earnings nor the drift after them pays in today's 200 largest US stocks.
