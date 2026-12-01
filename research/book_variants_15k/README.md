# Daily book variants at $15k and $0 commission (2026-11-24)

**Verdict: both swaps help a little, and doing both is best. The gain is too small to call
proven.** With risk parity in place of the trend sleeve and the vol-managed sleeve on QQQ
instead of SPY, the book's Sharpe (excess of T-bills) rises from 0.64 to 0.72, and CAGR from
6.4% to 7.0%. It improves in both halves (2008-2016: 0.72 to 0.78; 2017-2026: 0.57 to 0.67) and
at both account setups, so all three variants pass the pre-registered rule. But +0.08 is well
inside the noise: a Sharpe measured over about 9 years has a standard error of about 0.33.
Read it as "no worse and slightly better, for a clear structural reason". Risk parity cuts the
sleeve correlation with momentum from 0.85 to 0.59. It is not a discovery. At $15k and zero
commission the whole book paid only $26 in fees over 18 years, versus $538 at $5k on IBKR
Tiered.

**Re-scored 2026-11-24 ([scoring_audit](../scoring_audit/README.md)): the verdict holds.**
- **The comparison was tilted.** The excess Sharpe below charges T-bills on the whole account,
  while the simulator's idle cash (35% of the book on average) earns nothing. That favors
  whichever variant holds less cash.
- **With idle cash credited at T-bills, all three variants still pass in both halves.** V0 is
  0.707, V1 0.737, V2 0.751 and V3 0.781 (2008-16: 0.79 vs 0.73; 2017-26: 0.78 vs 0.69).
- **The gain from V3 is unchanged:** +0.074, versus +0.078 under the old scoring.

Rules written first: [protocol.md](protocol.md). Script: [compare.py](compare.py) (normal
backtester; the $0 plan is defined in the script, so live code is untouched). Configs:
`config/experiments/risk_parity.yaml`, `volmanaged_qqq.yaml`, `riskparity_volmanaged_qqq.yaml`.

## Results, 2008-2026 ($15k, $0 commission, SEC/FINRA fees kept, 5 bps slippage)

| | CAGR | Sharpe (excess) | Sharpe (rf = 0) | 2008-16 | 2017-26 | Max DD | Fees paid | Pass |
|---|---|---|---|---|---|---|---|---|
| SPY buy & hold | 10.9% | 0.55 | 0.62 | 0.42 | 0.69 | -52% | | |
| **V0 current book** | 6.4% | 0.64 | 0.82 | 0.72 | 0.57 | -11.2% | $26 | |
| V1 risk parity for trend | 6.6% | 0.68 | 0.86 | 0.74 | 0.63 | -11.1% | $25 | yes |
| V2 vol-managed QQQ for SPY | 6.8% | 0.68 | 0.85 | 0.76 | 0.60 | -10.9% | $28 | yes |
| **V3 both** | **7.0%** | **0.72** | **0.90** | **0.78** | **0.67** | **-10.6%** | $27 | yes |

Reference, $5k with IBKR Tiered: V0 6.1% / 0.60 ($538 in commissions and fees), V3 6.7% / 0.68
($479). The ordering is the same.

Sleeve correlations (daily returns):

| | with momentum | with vol-managed | with RSI(2) |
|---|---|---|---|
| Trend (V0) | **0.85** | 0.70 | 0.38 |
| Risk parity (V3) | **0.59** | 0.48 | 0.23 |
| Vol-managed SPY (V0) / QQQ (V3) | 0.63 / 0.63 | | 0.48 / 0.48 |

## Reading it
- The book has a higher Sharpe than SPY (0.72 vs 0.55) but runs at about 8% volatility with
  an 11% worst drawdown, so its CAGR is lower. Comparing CAGR alone is comparing different
  risk levels.
- Risk parity helps through diversification: it holds bonds, gold and commodities by inverse
  volatility, while trend mostly duplicated momentum. Vol-managed QQQ helps because the
  Nasdaq-100 has the fatter crashes that volatility scaling avoids. Both reasons come from
  separate, earlier studies, not from this backtest.
- Not tested here: sizing the sleeves by risk instead of capital, a portfolio-level
  volatility target or modest leverage, and replacing the weak RSI(2) sleeve. Each would need
  its own protocol.

## Decision
The owner's call: switching `config/settings.yaml` to V3 is supported but marginal. The
shadow and Alpaca paper ledgers for the daily book would start a new segment if the config
changes.
