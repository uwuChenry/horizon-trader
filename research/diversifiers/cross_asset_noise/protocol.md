# Protocol: noise-area intraday momentum on bond and gold ETFs (written 2026-11-24, before running)

**Idea.** Our QQQ noise-area sleeve ([strategy_survey](../../strategy_survey/README.md);
Zarattini, Aziz & Barbon 2024) rests on the mechanism in [Baltussen, Da, Lammers & Martens,
*JFE* 2021](https://academicweb.nd.edu/~zda/intramom.pdf): intraday momentum driven by hedging
flows, found in more than 60 futures markets, **including bonds and commodities**. If it also
works in Treasuries and gold, a second intraday momentum sleeve on a different asset class
would be flat overnight and uncorrelated with the equity book and with QQQ noise.

**Rule.** `intraday/market_momentum.py` noise-area at the paper's defaults, unchanged: 14-day
noise band around the open and previous close, checks at HH:00/HH:30 from 10:00, VWAP trailing
stop, exit at the official close. Sizing is the overlay setting from
[book_upgrade_15k](../../book_upgrade_15k/README.md): a 2% daily vol target, capped at 1.5x.
Massive minute bars, 2021-11 to 2026-11.

**Instruments.**
- **Primary: TLT + GLD**, 50/50 capital, each sized by its own vol target.
- Reported only: each alone, plus IEF, SLV and USO.

These were chosen as the most-traded bond, gold, silver and oil ETFs, before looking at any
result.

**Costs.** $15k, $0 commission (SEC/FINRA kept), 0.5c per share slippage on non-auction fills,
as for QQQ noise. Sensitivity: 1c.

**Pass.** Umbrella D1-D3 on the TLT+GLD sleeve. Also reported: before vs after the noise
paper's publication (2024-05-15), correlation with `qqq_noise`, and the signal before costs
(bps per trade, t). Because this extends a rule chosen after the SPY failure, a pass here
still needs forward data before any money goes in.
