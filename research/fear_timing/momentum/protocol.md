# Protocol: fear + momentum, long/short. Written 2026-11-24, before any results

The owner's follow-up to [the fear study](../README.md): "combine these with momentum. When the
market is going down and Fear & Greed is falling into fear (its rate of change), go short. When
the recovery starts, go long."

Data and timing are the same as in [../protocol.md](../protocol.md): SPY adjusted, ^VIX, the
F&G archive (2011+), T-bills. A signal at the close of t trades at the next open, 5 bps per
side (a flip from long to short pays twice).

**Shorts:** the return is -SPY plus T-bills on equity, minus 0.30%/yr borrow. Adjusted prices
mean shorts pay the dividends. Cash and short collateral earning T-bills is generous at $5k,
since IBKR pays no interest below $10k. This favors the timing rules, not buy-and-hold.

Note: CNN's F&G is built from 7 inputs, including S&P 500 momentum vs its 125-day average and
VIX vs its 50-day average. Part of any "F&G is falling" signal is therefore price momentum
again. Each F&G rule gets a price-only control to measure what F&G adds.

## Rules (positions +1 / 0 / -1)

**Literature trend rules** (month-end check, held for the month):
- L1 / L2: SPY vs its 10-month average of month-end closes ([Faber 2007](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461)).
  Long above. Below: cash (L1) or short (L2).
- L3 / L4: sign of SPY's 12-month return minus T-bills (time-series momentum,
  [Moskowitz, Ooi & Pedersen 2012](https://doi.org/10.1016/j.jfineco.2011.11.003)). Long if
  positive. Otherwise: cash (L3) or short (L4).

**The owner's rate-of-change rules** (daily, 2011+), lookback N in {5, 20} trading days:
- Down: SPY's N-day return < 0 AND F&G's N-day change < 0 -> short (L/S) or cash (L/F).
- Up: SPY's N-day return > 0 AND F&G's N-day change > 0 -> long.
- Otherwise keep the previous position. Start long.
- D5-LS, D5-LF, D20-LS, D20-LF. Controls (not tests): the same rules without the F&G
  condition (P5/P20), which shows what F&G adds.

**Trend + fear rebound** (daily): above the 200-day average, long. Below it:
- C-FG (2011+): long if the F&G low of the last 20 days is < 25 AND F&G rose over the last
  5 days ("recovery from extreme fear has started"). Otherwise short (LS) or cash (LF).
- C-VIX (1993+): long if the VIX high of the last 20 days is > 30 AND VIX fell over the last
  5 days. Otherwise short or cash. This is the only version that covers 2000-02 and 2008.
- Controls (not tests): the 200-day rule without the fear exception (S200-LS, S200-LF).

12 tests (L1-L4, 4 D rules, 4 C rules); 6 controls.

## Pass rule
- Every test: Sharpe (excess of T-bills) above SPY buy-and-hold in **both halves**. The halves
  are 1993-2009 / 2010-2026 for price and VIX rules, and 2011-2018 / 2019-2026 for F&G rules.
- D and C rules must also beat their control's full-period Sharpe. Otherwise F&G or VIX adds
  nothing.

Report CAGR, Sharpe, max drawdown, time long and short, trades per year, and the returns in
2000-02, 2008, 2020, 2022 and 2025. With 12 tests, one marginal pass is noise.
