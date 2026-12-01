# Upgrading the book in four steps at $15k, $0 commission (2026-11-24)

**Verdict: two of the three daily-book steps pass, and the intraday overlay is by far the
biggest lever, but it is the least proven.**
- **Dropping RSI(2)** costs nothing: Sharpe 0.718 to 0.728, pass.
- **Sizing sleeves by risk fails.** It tilts 40-50% into risk parity, and the 2008-2016
  Sharpe falls from 0.74 to 0.72.
- **1.5x leverage passes.** CAGR goes from 7.5% to 10.5%, about SPY's 10.8%, with a -19.8%
  worst drawdown against SPY's -52%. The Sharpe is unchanged at 0.76.
- **Overlaying ORB and QQQ noise** on the same account takes 2021-2026 from 9.7% a year and
  Sharpe 0.46 to 54% and 1.65, with a -14% worst drawdown, in both halves. That number
  depends on the intraday edges being real. If they deliver half their backtest edge, the
  stack makes 28% at Sharpe 0.95. At zero edge it is worse than the book alone (Sharpe 0.25,
  -26% drawdown). Both intraday strategies were built on this same data, so this is
  in-sample. The paper trading now running is what decides it.

**Re-scored 2026-11-24 ([scoring_audit](../scoring_audit/README.md)): the RSI(2) step flips.**
- **The scoring here was biased toward dropping RSI(2).** Sharpe was taken net of T-bills on
  the whole account, but the simulator's idle cash earns nothing. RSI(2) sits in cash 87% of
  the time, so its allocation was charged interest it never earned.
- **With idle cash credited at T-bills**, S0 keeps the edge: 0.781 vs S2 0.767. The
  pre-registered rule (S2 >= S0) **fails**. The gap is small and inside the noise, but
  "dropping RSI(2) costs nothing" no longer holds.
- **The other verdicts stand:**
  - Risk sizing fails (S3: 0.794, first half 0.731 < 0.745).
  - 1.5x leverage passes (S4: 0.768, CAGR up in both halves, -19.8% max DD).
  - The overlays are unchanged: S4 + ORB + QQQ noise is 1.70 vs 1.69, since the intraday
    sleeves hold no cash overnight.
- **Crediting idle cash needs the cash parked in a T-bill ETF.** IBKR pays no interest on the
  first $10k, and a reduced rate under $100k NAV.

Rules written first: [protocol.md](protocol.md). Script: [run_steps.py](run_steps.py) (the
normal daily backtester, `orb_ideas` and `market_momentum`; the $0 plans are defined in the
script, so live code is untouched). Starting point: V3 from
[book_variants_15k](../book_variants_15k/README.md).

## Daily-book steps, 2008-2026 ($15k, $0 commission, SEC/FINRA fees and 5 bps kept)

| Step | CAGR | Sharpe | 2008-16 | 2017-26 | Vol | Max DD | Pass |
|---|---|---|---|---|---|---|---|
| SPY buy & hold | 10.8% | 0.55 | 0.42 | 0.69 | 19.8% | -52% | |
| S0 V3 book | 7.0% | 0.72 | 0.78 | 0.67 | 7.8% | -10.6% | |
| S2 drop RSI(2) | 7.8% | 0.73 | 0.74 | 0.72 | 8.9% | -12.0% | **yes** (no harm) |
| S3 size by risk | 7.5% | 0.76 | 0.72 | 0.78 | 8.2% | -13.5% | **no** (first half lower) |
| S4 1.5x on S3 | **10.5%** | 0.76 | 0.70 | 0.81 | 12.3% | **-19.8%** | **yes** (CAGR up in both halves, DD within 20%) |
| S4b 1.5x on S2 (after the fact) | 10.9% | 0.73 | 0.72 | 0.75 | 13.4% | -18.2% | not a test |

- S3's inverse-volatility weights gave risk parity 39-51% in most years, because it is the
  calmest sleeve. That diluted momentum when momentum was working.
- S4 borrows 23% of equity on average, at most 35%, charged at the T-bill rate + 1.5% (IBKR
  Pro under $100k). Leverage does not improve the Sharpe. It buys SPY-like returns at about
  40% of SPY's worst drawdown.
- S4b shows the leverage result doesn't depend on S3. Without risk sizing it is about the
  same.

## Intraday overlays, 2021-11-15 to 2026-11-23 (same account, daily returns add)

ORB: baseline, top-1, 1 ATR stop, stop-limit entry, measured stop slippage, capped at 1.0x.
QQQ noise: 2% vol target, 0.5c slippage, capped at 1.5x. Both use $0 plans.

| | CAGR | Sharpe | 2021-23 | 2024-26 | Vol | Max DD | Pass |
|---|---|---|---|---|---|---|---|
| SPY buy & hold | 10.6% | 0.44 | 0.05 | 0.79 | 17.5% | -25% | |
| ORB alone | 17.4% | 0.75 | 0.57 | 0.86 | 18.6% | -20% | |
| QQQ noise alone | 19.4% | 1.35 | 1.79 | 1.03 | 10.7% | -11% | |
| S3 book | 7.4% | 0.40 | -0.18 | 0.74 | 9.1% | -12% | |
| S3 + ORB + QQQ noise | 50.4% | 1.69 | 1.53 | 1.80 | 23.5% | -13% | yes |
| S4 book (1.5x) | 9.7% | 0.46 | -0.09 | 0.79 | 13.7% | -17% | |
| S4 + ORB | 28.7% | 1.03 | 0.57 | 1.30 | 23.4% | -20% | |
| S4 + QQQ noise | 31.1% | 1.44 | 1.31 | 1.53 | 17.1% | -10% | |
| **S4 + ORB + QQQ noise** | **53.7%** | **1.65** | 1.43 | 1.80 | 25.7% | -14% | **yes** |

Correlations of daily returns: book vs ORB 0.03, book vs QQQ noise -0.03, ORB vs QQQ noise
0.01. Combined intraday gross: mean 2.1x, 95th percentile 3.2x, max 3.84x, within IBKR's 4x
by construction.

**If the intraday edges are smaller live** (each sleeve's daily mean cut to a share of its
backtest mean, volatility unchanged):

| Edge kept | CAGR | Sharpe | 2021-23 | 2024-26 | Max DD |
|---|---|---|---|---|---|
| 100% (backtest) | 53.7% | 1.65 | 1.43 | 1.80 | -14% |
| 50% | 28.4% | 0.95 | 0.67 | 1.13 | -19% |
| 0% | 7.2% | 0.25 | -0.09 | 0.47 | -26% |

The big CAGR is not an arithmetic slip. Three uncorrelated streams stacked on the same
capital add their mean returns, while volatility grows only with the square root. That is the
diversification effect working, and it is also why a dead edge (the 0% row) would turn into
pure added risk.

## What to do with this
- **Now, low risk:** drop RSI(2) (S2). Keep fixed sleeve allocations; don't adopt risk sizing.
- **When the account allows margin:** 1.5x on the daily book is a modest, tested step to
  SPY-like returns with a much smaller drawdown. Check margin rates and the account type
  first.
- **The overlay** decides most of the upside and needs live evidence. ORB (IBKR paper) and
  QQQ noise (Alpaca paper) already run separately. Compare their paper P&L per trade with the
  backtest's after a few months. Paper fills don't show real slippage, so small live trades
  are the final check.
- Running all three in one account needs a combined buying-power check (the 4x cap), which the
  runners don't have yet. The account's intraday margin / PDT status must allow daily round
  trips at $15k: FINRA 26-10 removed the $25k minimum from 2026-06-04, with broker phase-in to
  2027-10-20.

## Caveats
- The overlay test is in-sample for both intraday strategies. QQQ was chosen after SPY's noise
  test failed, and ORB's realistic slippage sits between assumptions. The 5-year window has
  about 1,260 days, which is about 2.5 years per half.
- S4's leverage is modelled as a daily-rebalanced return scaling with margin interest. Real
  rebalancing uses the 2% band, so it is slightly optimistic.
- Not modelled: taxes, whole shares (fractional assumed), and interest on idle cash (0%, as
  in the repo's backtester).
