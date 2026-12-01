# Short VIX futures carry with a term-structure filter (2026-11-24)

**Verdict: dead as a diversifier. It earns a premium, but the premium is equity crash risk.**
Holding SVXY (short VIX futures) only while the VIX is below the 3-month VIX made 17.1% a year
from 2011 at Sharpe 0.55 (t 2.1), positive in both halves (0.73, then 0.28). It is the only
standalone positive t > 2 in this study. But it is 0.54 correlated with the book and 0.59 with
SPY, and on the book's worst days it falls 2.7 times as much (tail beta 2.70). It fails D2,
and adding it doesn't lift the book in 2017-26. The contango filter stepped aside for March
2020 (0.0%), but couldn't help on 2018-02-05, when SVXY lost 32% in one session
("Volmageddon") and -58% for the year. Since then it has swung between +76% (2023) and -35%
(2024).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.vix_carry`. SVXY's actual prices (-1x until
2018-02-27, -0.5x since), signal at the close, traded at the next close, 5 bps per side.

| | Value |
|---|---|
| CAGR / Sharpe / t / vol / max DD | 17.1% / 0.55 / 2.12 / 45% / -66% |
| Halves (Sharpe) | 0.73 / 0.28 |
| Corr book (daily / weekly), SPY | 0.54 / 0.53, 0.59 |
| Tail beta to the book | **2.70** |
| Book -> + candidate at half its vol (h1, h2) | 0.84 / 0.67 -> 0.89 / 0.66 |
| Days invested | 93% |
| 2018-02-05 / March 2020 | -32.0% / 0.0% |
| SVXY buy-and-hold | Sharpe 0.51, max DD -95% |

**What it means**
- The volatility premium is real, but it is the same risk the book already carries, in a
  more concentrated form. Adding it raises return and drawdown together. That is leverage on
  equity risk, not diversification.
- Of the known premia, it is the one that passes D1 here, and it fails D2 by construction.
  Together with FX carry (0.59 corr with SPY), it shows the "alternative" premia available
  through ETFs are mostly equity risk in disguise.
