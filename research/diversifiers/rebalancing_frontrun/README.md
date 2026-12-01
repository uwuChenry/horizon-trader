# Front-running 60/40 rebalancing, SPY vs IEF (2026-11-24)

**Verdict: dead. The effect shows up in the paper's own sample, then turns negative after
it.** With the paper's exact signals ([Harvey, Mazzoleni & Melone, NBER
w33554](https://www.nber.org/papers/w33554)) on SPY and IEF, the replication at the paper's
idealized timing (signal at the close, held to the next close, uncapped, no costs) earns a
Sharpe of 0.64 up to 2023-03-17, where the paper's sample ends. The paper reports 1.11 on
futures. **After 2023-03-17 the same replication is at -0.99**, a 1.1% annual loss. The
implementable version (signal at the close, traded at the next open, capped at 1x per leg, 5
bps per side) loses 1.8% a year from 2002, Sharpe -0.34, -48% max drawdown. It turns over 41x
equity a year per leg, so costs alone are about 4% a year. Its correlation with the book is low
(0.08), but there is nothing to diversify with: it fails D1 and D3.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.rebalancing` (`diversifiers/rebalancing.py`).
Data: SPY and IEF total return (yfinance), 2002-08 to 2026-11.

| Variant | CAGR | Sharpe | t | Max DD | Sharpe to 2023-03 | Sharpe after | Corr book | Verdict |
|---|---|---|---|---|---|---|---|---|
| P0 replication: close timing, uncapped, gross | 4.4% | 0.46 | 2.26 | -14% | 0.64 | **-0.99** | | can't pass |
| P1 MOC timing, capped, net | 0.0% | -0.11 | -0.52 | -31% | 0.09 | -1.71 | 0.05 | dead |
| **P2 next open, capped, net (primary)** | -1.8% | **-0.32** | -1.58 | -48% | -0.19 | -1.58 | 0.08 | **dead** |
| P2, threshold half only | -0.2% | -0.23 | -1.11 | -22% | -0.03 | -2.67 | | reported |
| P2, calendar half only | -1.8% | -0.49 | -2.43 | -40% | -0.38 | -1.41 | | reported |
| P2 at 1 bp slippage | 1.5% | 0.09 | 0.42 | -15% | 0.21 | -1.02 | | reported |
| P1 at 1 bp slippage | 3.3% | 0.32 | 1.59 | -14% | 0.50 | -1.17 | | reported |

P2 by year: positive in only 8 of 25 years. 2008 (+29.7%) carries the whole first half; 2026
to date is -10.2%.

**What it means**
- The paper's 9.6% CAGR alpha is close-to-close on futures. On ETFs the gross effect is about
  half, and it needs the closing print. Moving the trade to the next open removes most of it.
  The calendar half needs that close even more.
- Out of sample, after the paper's data ends, the signal has the wrong sign whatever the
  timing. The NBER version came out in March 2025, but the data cut-off is what matters for a
  clean test. Either the effect was never this strong, or front-runners now trade it.
- A futures account would cut costs, but it can't fix an out-of-sample sign flip.

Caveat: the paper's "Calendar_-4" reversal day is ambiguous. We used the 5th-to-last session
of the previous month. The calendar half loses with or without it, because 4 of its 6 position
days are the last week.
