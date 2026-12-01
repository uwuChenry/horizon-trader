# Market-neutral momentum across sector and country ETFs (2026-11-24)

**Verdict: dead. Without market beta, ETF momentum has lost money for 25 years.** Long the
strongest third and short the weakest third by 12-1 month return, dollar-neutral and rebalanced
monthly: the 9 sector SPDRs made -1.9% a year from 2000 (Sharpe -0.12, -54% max drawdown), and
20 country ETFs made -5.1% a year from 1997 (Sharpe -0.53, t -2.3, -67% max drawdown). Both lost
in both halves and lowered the book's Sharpe when added. They aren't cleanly uncorrelated
either: 0.48-0.54 with the winners momentum sleeve. Both crashed in the 2009 momentum crash
(-18% and -26%).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.xs_etf_momentum`. $15k, $0 commission, 5 bps
(sectors) / 10 bps (countries) per side, 1%/yr borrow on shorts.

| Variant | From | CAGR | Sharpe | t | h1 / h2 | Max DD | Corr book | Corr winners | 2009 / 2022 | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| SECT (9 sector SPDRs) | 2000-01 | -1.9% | -0.12 | -0.52 | -0.16 / -0.08 | -54% | 0.20 | 0.54 | -18% / +28% | dead |
| CTRY (20 country ETFs) | 1997-04 | -5.1% | -0.53 | -2.31 | -0.39 / -0.69 | -67% | 0.08 | 0.48 | -26% / -13% | dead |

**What it means**
- The book's long-only ETF momentum works because it holds the strongest assets *and* steps
  aside when they all fall (the trend filter). The cross-sectional spread on its own, long
  winners and short losers, has not paid on these ETFs since the late 1990s. Asness et al.'s
  country momentum used futures and a longer, earlier sample.
- Shorting the losers adds borrow cost and crash risk (2009) without adding return. That is
  another reason not to make the momentum sleeve market-neutral.
