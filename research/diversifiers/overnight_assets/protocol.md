# Protocol: overnight-only holding of gold and Treasury ETFs (written 2026-11-24, before running)

**Idea.** For US stocks, most long-run return has historically come overnight (close to open).
For gold, practitioners report the same split for a different reason: price discovery happens
in Asian and London hours, while the New York session drifts lower (often linked to the London
PM fix and US-hours selling). If GLD earns its return overnight, holding it only from the close
auction to the next open auction keeps that return with half the exposure, and lowers the
correlation with the book's daytime risk. Treasuries (TLT, IEF) are checked with the same rule.

**Data.** yfinance daily open and close (dividend-adjusted, so ex-dates don't distort
close-to-open), GLD from 2005, TLT and IEF from 2003, through 2026-11. Overnight return =
open(t) / close(t-1) - 1; intraday = close(t) / open(t) - 1.

**Strategies (fixed):**
- **O1 GLD overnight (PRIMARY):** buy GLD at the close (MOC), sell at the next open (MOO),
  every session, 1x.
- O2 TLT overnight and O3 IEF overnight: the same rule, reported.
- Reported decomposition: the mean annualized overnight and intraday return of each ETF, by
  half.

**Costs.** $15k, $0 commission. Each auction fill pays 1 bp (GLD, TLT and IEF quote about 1 bp
wide and auctions cross at one price). SEC/FINRA on the daily sale. That is 2 fills a day, about
5% a year at 1 bp. Sensitivity: 0 and 2 bps.

**Pass.** Umbrella D1-D3 on O1. A sleeve that holds an asset only half the time must beat its
own buy-and-hold on Sharpe in both halves to be worth trading; that is reported for each.
