# Protocol: the dividend-month premium, market-neutral (written 2026-11-24, before running)

**Idea.** Investors who want dividends buy stocks before they pay, so stocks earn abnormal
returns in months when they are predicted to pay one. [Hartzmark & Solomon, *JFE* 2013, "The
Dividend Month Premium"](https://doi.org/10.1016/j.jfineco.2013.02.015): about 41 bps a month
abnormal, 1927-2011, present in large firms, not explained by risk. The month is predictable
from the firm's own schedule (quarterly payers pay in the same months each year), so the
signal is known in advance. It is a different mechanism from the earnings premium, which failed
here.

**Data.** Dividend histories (ex-dates, cash amounts) from yfinance for every ticker ever in the
point-in-time top 200, 2020-2026. Prices: Massive daily, split-adjusted, **price only**. The
long/short spread is computed on price returns plus each stock's own dividends, so the long
leg's payouts count. Dividends paid on the short leg are charged, which a short seller owes.
Withholding tax (30% for non-US holders on longs) is reported as a sensitivity.

**Predicted dividend month** for month m: the stock had an ex-dividend date in month m-12
(Hartzmark-Solomon's main predictor, a year earlier). Known at the end of month m-1.

**Strategy (one variant):** at each month-end, among the point-in-time top 200, go long the
stocks predicted to pay next month and short the ones predicted not to pay. Equal weight, 1x
per side, traded at the next open (`sim.run_weights`), held for the month. Dividends: the long
leg is credited and the short leg debited on each ex-date, at weight x dividend / previous
close.

**Costs.** $15k, $0 commission. 2 bps per side, SEC/FINRA, 1%/yr borrow on the short leg.
Sensitivity: 5 bps, and longs' dividends taxed at 30%.

**Pass.** Umbrella D1-D3. Also reported: the share of predicted payers that actually paid that
month.
