# Protocol: book variants at $15k and $0 commission. Written 2026-11-24, before any results

Owner's request: test the combined daily book with risk parity in place of the trend sleeve
and with the vol-managed sleeve on QQQ instead of SPY, assuming **$15k and zero commissions**.
The QQQ idea comes from the [rebound study](../fear_timing/rebounds/README.md) (vol-managed
QQQ: Sharpe 0.63 vs 0.35 since 2000). The risk parity idea comes from
[research/risk_parity](../risk_parity/README.md).

## Variants (allocations unchanged: 0.30 / 0.25 / 0.20 / 0.15, 10% cash)
- **V0 current book**: `config/settings.yaml` (momentum, trend, vol-managed SPY, RSI(2)).
- **V1 risk parity for trend**: `config/experiments/risk_parity.yaml` (existing).
- **V2 vol-managed QQQ for SPY**: `config/experiments/volmanaged_qqq.yaml`.
- **V3 both**: `config/experiments/riskparity_volmanaged_qqq.yaml`.

All sleeve parameters stay at their defaults. Nothing is tuned.

## Conditions
- Main: $15,000 starting cash; **$0 commission** with the SEC and FINRA fees on sells kept, as
  at Alpaca; 5 bps slippage; fractional shares (4 decimals); 2008-01-01 to the latest close.
  The engine is the normal backtester (`backtest.run.backtest`): signals at the close, fills at
  the next open, 2% rebalance band.
- Reference, reported but not judged: the same four at $5k with IBKR Tiered, the owner's
  current IBKR setup.

## Pass rule (fixed in advance)
A variant beats the current book if its combined-book Sharpe (excess of 13-week T-bills) is
higher than V0's:
1. over 2008-2026, and
2. in both halves: 2008-2016 and 2017-2026.

Four variants, so expect differences of about 0.1 in Sharpe to be within noise. With about 9
years per half, the standard error of a Sharpe ratio is roughly 0.33.

Also reported: CAGR, Sharpe at a 0% risk-free rate (the repo's usual convention), max
drawdown, costs paid, and the correlations between sleeves in V0 and V3.
