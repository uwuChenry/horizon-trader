# Month-end dollar flows from equity hedge rebalancing (2026-11-24)

**Verdict: dead. At daily-close resolution, UUP shows no month-end hedge-rebalancing effect.**
Foreign holders of US equities should sell dollars into the month-end London fix after US
stocks outperform, and buy after they lag ([Melvin & Prins
2015](https://doi.org/10.1016/j.finmar.2014.10.004)). Taking UUP opposite to the month's
SPY-minus-EFA performance over the last two sessions returned -11.7 bps per month in 2008-14
(t -1.35, the wrong sign) and -0.2 bps from 2015 (t -0.05). A placebo window 10 sessions
earlier behaves the same (-14.6 and -2.6 bps). The sleeve lost 1.4% a year (Sharpe -0.64) and
lowers the book's Sharpe in both halves. It is uncorrelated (0.01), but it has no edge.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.fx_month_end`. 3 bps per side, MOC entries and
exits.

**Why it may differ from the paper:** the flow happens at 11:00 New York on the last day, and
any reversal after the fix is inside a close-to-close return. The effect may live in the fix
window itself, which needs intraday FX data and FX execution. Through a US-listed ETF at daily
closes, it isn't there. So the month-end flow that pays here is the bond-index one, not the
FX-hedge one.
