# Protocol: overnight persistence and intraday reversal in large caps (written 2026-11-24, before running)

**Idea.** Some investors trade at the open and others during the day, and their demand
persists. Stocks with high recent **overnight** returns (close to open) keep earning overnight
and give it back intraday.
- [Lou, Polk & Skouras, *JFE* 2019, "A tug of war: Overnight versus intraday expected
  returns"](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf).
- [Aboody, Even-Tov, Lehavy & Trueman, *JFQA* 2018, "Overnight Returns and Firm-Specific
  Investor Sentiment"](https://doi.org/10.1017/S0022109017000989): short-horizon overnight
  returns persist, then reverse.

A dollar-neutral version trades only in the opening and closing auctions. That costs almost
nothing at a $0-commission broker that accepts market-on-open and market-on-close orders
(Alpaca: `opg`/`cls`), and it should be close to uncorrelated with everything we run.

**Data.** Massive daily bars, all US common stocks including delisted names, 2021-11-15 to
2026-11-20, split-adjusted, price only. Checked 2026-11-24 on 5 large caps: the daily open
equals the 9:30 opening print, and the daily close is the official close, not the last minute
bar. So both are auction prices.

**Universe.** The 200 largest US common stocks by market cap at the previous month-end
(point-in-time Massive caps, as in winners momentum).

**Signal** (known at the close of day t): ON_i = the sum of log overnight returns
ln(open_d / close_{d-1}) over the 21 sessions d = t-20..t. A stock needs all 21.

**Strategies (fixed):**
- **S1 overnight persistence:** at the close of t (MOC), long the 20 highest-ON names and
  short the 20 lowest, equal weight, 1x long and 1x short. Exit at the open of t+1 (MOO).
- **S2 intraday reversal:** at the open of t+1 (MOO), short the 20 highest-ON names and long
  the 20 lowest, 1x each side. Exit at the close of t+1 (MOC). The signal is known at close t,
  so there is no lookahead.
- **S3 = S1 + S2 (PRIMARY):** the S1 book held overnight and the opposite book held intraday.
  Overnight gross is 2x (Reg T allows it), intraday gross 2x.

**Costs.** $15k, $0 commission. Each auction fill pays 1 bp slippage per side, to cover gaps
between the printed and achieved auction price. SEC $20.60/$1M and FINRA TAF on sells, plus
1%/yr borrow on short notional held overnight. Sensitivity (reported only): 0 and 3 bps per
side. A $5k IBKR Tiered row is reported too: about 40 orders a day at $0.35 minimum means it
can't work there, and the row shows by how much.

**Pass.** Umbrella D1-D3 on **S3**. S1 and S2 are reported as components. A component that
would pass while S3 fails is labelled a post hoc lead that needs forward data, not a pass.

**Caveats fixed in advance.** Prices are price only, so an ex-dividend day shows up as a
negative overnight return without the dividend. Longs held across an ex-date are understated
and shorts overstated by the dividend, about 0.3-1% on those nights. The bias in the long/short
spread should be small because ex-dates are spread across both legs. The share of position
nights that cross an ex-date will be reported if dividend data can be loaded.
