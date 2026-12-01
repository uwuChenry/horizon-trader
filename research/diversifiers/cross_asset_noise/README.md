# Noise-area intraday momentum on bond, gold and commodity ETFs (2026-11-24)

**Verdict: dead. The intraday momentum that works on QQQ doesn't carry over to Treasuries or
gold.** The same noise-area rule, at the overlay's sizing (2% daily vol target, 1.5x cap, 0.5c
slippage, $0 commission), on TLT + GLD made 1.8% a year from 2021-11, below T-bills (Sharpe
-0.35). Half by half it was 0.05 and then -0.74, and -0.63 after the paper's publication. Before
costs the signal is weak everywhere outside equities: TLT +0.6 bps per trade (t 0.6), IEF +0.5
(t 0.9), SLV +0.3 (t 0.1). GLD is the best at +2.3 bps (t 1.9), but after sizing and costs it
makes only Sharpe 0.18. USO goes the *other* way, -5.3 bps per trade (t -2.4), so oil reverts
intraday. That is a post hoc observation, not a strategy. The sleeve is uncorrelated with
everything (-0.06 with the book, 0.00 with QQQ noise), but it has no edge.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.cross_asset_noise` (`market_momentum.py`
unchanged; the runner builds its minute caches for 5 tickers in one pass, about 90 s).

| Sleeve | CAGR | Sharpe | Pre-pub / post-pub | Sharpe @1c | Signal bps/trade (t) | Corr QQQ noise | Corr book |
|---|---|---|---|---|---|---|---|
| **TLT + GLD (primary)** | 1.8% | **-0.35** | -0.05 / -0.63 | | | 0.00 | -0.07 |
| TLT | -1.8% | -0.75 | -0.34 / -1.28 | -1.13 | +0.6 (0.6) | -0.03 | -0.06 |
| GLD | 5.2% | 0.18 | 0.32 / 0.09 | 0.03 | +2.3 (1.9) | 0.03 | -0.04 |
| IEF | -2.1% | -1.65 | -1.06 / -2.72 | -2.39 | +0.5 (0.9) | -0.01 | -0.07 |
| SLV | -5.3% | -0.80 | -1.44 / -0.20 | -1.45 | +0.3 (0.1) | 0.08 | -0.01 |
| USO | -12.0% | -1.46 | -1.22 / -1.73 | -1.70 | **-5.3 (-2.4)** | 0.02 | 0.00 |

The primary fails D1 (half 2 Sharpe -0.74) and D3. By year, TLT + GLD made -0.5%, +1.3%,
+7.2%, +2.9%, -3.6% and +1.8% (2021-2026).

**What it means**
- Baltussen et al.'s hedging-flow story is strongest where leveraged ETFs and option dealers
  must trade with the day's move: equity indices. In these ETFs the effect is too small to
  survive the sizing and costs of a $15k account.
- QQQ noise stays a one-off: its out-of-sample evidence is still only its own post-publication
  period plus the paper trading now running.
