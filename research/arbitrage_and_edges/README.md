# Arbitrage, parity and where returns actually come from

Written 2026-09-29, a summary of a Q&A session. No backtests here: this note explains why most
"free money" isn't, what quant funds run instead, and what this repo can copy at $5k. The
implementation plan is in [quant_reading_list.md](../quant_reading_list/README.md); the results are in
[multifactor.md](../multifactor/README.md).

## Prediction-market arbitrage (Polymarket vs Kalshi)

**Mechanics:** YES + NO on the same event pays exactly $1. If YES on one venue plus NO on the
other costs less than $1 after fees, you've locked in the difference.

**Worked example:** Polymarket YES at 55¢, Kalshi NO at 42¢, total 97¢, so a 3¢ gap.
- Kalshi's taker fee is about 0.07 × price × (1 − price) per contract, rounded up per order:
  ~1.7¢ at 42¢. Polymarket charges nothing on most markets but has been adding taker fees to
  some, so check.
- That leaves ~1.3¢ on 98.7¢. If the event resolves in 4 months, that's ~4% a year, about
  the T-bill rate, with risks T-bills don't have.

**Why gaps persist:**
1. **Resolution mismatch, the big one.** Markets that look identical can differ in deadline
   (ET vs UTC, "by" vs "on"), source, or what counts ("announced" vs "signed"). Kalshi
   settles by its CFTC contract rules; Polymarket by UMA token-holder vote, which has produced
   disputed outcomes (the March 2025 Ukraine minerals-deal market). If the two resolve
   differently you lose both legs, not just the gap. Many visible gaps are the market pricing
   this risk.
2. **Leg risk:** one side fills, the other moves.
3. **Thin books:** the top-of-book price may cover $50.
4. **Capital lock-up** until resolution. Kalshi pays interest on balances; Polymarket's USDC
   earns nothing (except some long-dated markets), and getting money in and out through
   crypto costs extra.
5. **Access:** both venues restrict countries and the list changes. Check both for the
   owner's country first.

**Who wins:** [Saguillo et al. 2025](https://arxiv.org/abs/2508.03474) estimate ~$40M of
arbitrage taken on Polymarket from April 2024 to April 2025, much of it inside multi-outcome
markets whose YES prices summed to less than $1, and most of it by a few automated accounts.
The easy gaps close within seconds.

## Crypto arbitrage

| Type | How | Realistic at $5k? |
|---|---|---|
| Cross-exchange | buy on A, sell on B | Rarely: gaps between major exchanges are a few basis points, below ~0.1% taker fees; needs coins pre-positioned on both exchanges. Regional premiums (Korea's "kimchi premium") persist because capital controls block the arbitrage. |
| Triangular | BTC→ETH→USDT→BTC on one venue | No: co-located bots |
| DEX↔CEX / MEV | on-chain vs exchange price gaps | No: specialised bots pay nearly all the profit away to get their transactions in first |
| **Cash-and-carry / funding** | own spot, short the perpetual, collect funding | **Yes, but it's carry, not arbitrage:** exchange failure (FTX), negative funding, liquidation of the short leg. Paid 20-40%/yr in 2021, often single digits now, sometimes below T-bills. |

## Options: put-call parity

**C + PV(K) = S + P** (European, no dividends). Conversions (long stock + long put + short
call), reversals (the opposite) and box spreads (bull call spread + bear put spread) all turn
this into a synthetic bond.

**Why it doesn't pay at the prices you can trade:** stock $100, 6-month 100-strike, rates 4%,
so PV(K) = $98.02.
- At the mid: 100.00 + 3.15 − 5.15 = 98.00, which looks like 2¢ free.
- At executable prices: 100.01 + 3.20 − 5.10 = 98.11, a 9¢ loss before ~$2 of commissions per
  100-share conversion.

Market makers price off parity, so it holds to pennies at the bid and ask. Apparent violations
are:
- **Hard-to-borrow stocks:** the gap is the borrow fee.
- **Dividends:** plus early exercise of the short call just before the ex-date.
- **American exercise:** US stock and ETF options, including SPY, can be assigned early. The
  2019 WallStreetBets SPY box spread blew up this way.
- **Stale or wide quotes.**
- **Pin risk** at expiry.

**What it's good for:**
- Reading implied borrow cost, dividends and interest rates from option prices.
- **SPX box spreads** (European, cash-settled) to lend or borrow near the T-bill rate. At $5k
  the borrowing saving is ~$50/yr. The lending side may matter more if IBKR pays nothing on
  the first $10k of cash (verify), but plain T-bills do the same job.

## Is market making the only way to beat the market?

No. Returns above the index come from five places:

| Source | Paid for | Examples |
|---|---|---|
| Risk premia | holding risks others avoid | equity, value, carry, selling volatility |
| Behavioural mispricing | others' predictable mistakes | momentum, post-earnings drift, reversals |
| Liquidity and insurance | taking the other side of forced trades | market making, merger arbitrage, index flows |
| Information | knowing or processing better | alternative data, text, fundamental research |
| Structure | rules that stop others acting | benchmark-hugging, leverage limits, short limits |

Market makers live in the third row. Mid- to long-horizon quants live mostly in the first two.

### What mid- to long-horizon quants run
1. **Multi-factor equity long/short** (AQR, Two Sigma, D.E. Shaw's and Millennium's systematic
   arms, Renaissance's institutional funds):
   - hundreds of weak signals: value, momentum, quality, low beta, revisions, short interest,
     accruals, seasonality
   - a risk model keeps the book near market-neutral, at 4-8x gross
   - each signal's Sharpe is ~0.2-0.5; combined, 1-2
2. **Managed futures / trend:** time-series momentum on 50-100+ futures
   ([Moskowitz, Ooi & Pedersen 2012](https://papers.ssrn.com/abstract=2089463)). Sharpe
   ~0.5-0.8, pays in crises.
3. **Multi-asset style premia:** value, momentum, carry and defensive in every asset class
   ([Value and Momentum Everywhere](https://pages.stern.nyu.edu/~lpederse/papers/ValMomEverywhere.pdf);
   [Carry, NBER w19325](https://www.nber.org/papers/w19325);
   [Betting Against Beta](https://www.johnhcochrane.com/s/BettingAgainstBeta.pdf)).
4. **Risk parity:** weight by risk, then lever
   ([Leverage Aversion and Risk Parity](https://www.aqr.com/Insights/Research/Journal-Article/Leverage-Aversion-and-Risk-Parity)).
5. **Systematic events:** earnings drift, index changes, merger arbitrage, text/NLP.

Their signals are mostly published. The edge is breadth (IR ≈ IC × √breadth), near-zero costs,
cheap shorting and leverage, and the discipline to sit through drawdowns (value lost most of
2018-2020). Published anomalies lose about half their return after publication
([McLean & Pontiff 2016](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12365)); a new
factor needs t > 3 ([Harvey, Liu & Zhu 2016](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2249314)).
This repo saw the same decay in ORB and noise-area momentum.

### Where horizon-trader already stands
- `position_momentum`, `position_trend` and `position_volmanaged` are the retail-sized versions
  of cross-asset momentum, CTA trend and volatility management.
- The combined book (Sharpe 0.83 vs SPY 0.64, max drawdown -12% vs -52%, CAGR 6.5% vs 11.3%)
  is the typical quant profile: better risk-adjusted, lower raw return. Funds beat the index
  on raw return only by adding leverage.
- At $5k the constraint is breadth and per-order minimums, which is why single large-cap alphas
  never reached t > 2 here.
- **What a small account can do that funds can't:** no benchmark, no redemptions, patience,
  and it can use capacity too small to interest a fund.

## What mid-frequency firms do (Quadrature and similar)

Mid-frequency means holding periods from minutes to a few days. That's too slow to need a
latency race and too fast to be a monthly factor fund. Examples: Quadrature (London, founded
2008 by Greg Skinner and Suneil Setiya, ~$8.4bn AUM per
[Wikipedia](https://en.wikipedia.org/wiki/Quadrature_Capital), ~£2.2bn revenue in the year to
January 2026 per its UK accounts via
[Hedgeweek](https://www.hedgeweek.com/quadrature-pays-360m-dividend-after-ninefold-profit-surge/)),
Qube, Squarepoint, G-Research, PDT. These firms publish almost nothing. Quadrature's holding
periods aren't public, so what follows describes the general style, not that firm's book.

**How it works.** The alpha is only one of five parts:
1. **Forecasts:** thousands of weak predictions of each stock's *residual* return (after market,
   sector and style factors) over the next minutes to days. Typical inputs:
   - short-term reversal after moves with no news, which pays for supplying liquidity
   - order-flow and order-book imbalance, volume surprises
   - lead-lag: the sector ETF, futures and peers move first and laggards catch up
   - intraday seasonality: a stock's return in one half-hour slot predicts the same slot on
     later days for weeks ([Heston, Korajczyk & Sadka, *JF* 2010](https://arxiv.org/pdf/1005.3535.pdf))
   - overnight vs intraday returns ([Lou, Polk & Skouras, *JFE* 2019](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf))
   - predictable flows: index rebalances, month-end, leveraged-ETF and option-hedging trades
     near the close ([Baltussen, Da, Lammers & Martens, *JFE* 2021](https://academicweb.nd.edu/~zda/intramom.pdf))
   - events read quickly: earnings, analyst revisions, news text
2. **Risk model:** keeps the book neutral to the market, sectors and styles, so P&L comes from
   the residual.
3. **Optimizer with a cost model:** trades only partway toward a target that already accounts
   for how fast each forecast decays ([Gârleanu & Pedersen, *JF* 2013](https://www.nber.org/papers/w15205)).
4. **In-house execution:** posts limit orders when the forecast allows, earning the spread
   instead of paying it. Alpha per trade is a few bps to ~20 bps and costs are the same order
   of magnitude, so execution is half the edge.
5. **Financing and plumbing:** borrow on thousands of names, 4-8x gross leverage, tick and
   depth data, and a simulator with realistic fills.

**Why the Sharpe is high and the capacity small.** IR ≈ IC × √breadth. Re-forecasting 2,000
names every day gives ~500,000 bets a year (√ ≈ 700). Five names a day gives ~1,250 (√ ≈ 35).
At the same IC that's about 20x the information ratio, before correlation between bets (which
shrinks both). Market impact grows with size, so capacity stops at a few billion. Firms like
these hand back outside money instead of growing.

**The cost gap at $5k.** A $1,000 position at Tiered pays the $0.35 minimum plus fees, ≈ 3.8
bps per side, or ~8-9 bps per round trip including the spread. A fund pays ~1-2 bps, and less
than zero when its passive orders earn the spread. A 10-bp signal that pays a fund leaves
nothing here. This repo hit the same wall with weekly reversal ($11k of commissions on $5k),
the 12-EMA rule and SPY noise area (the $1 minimum ate most of the gross).

**What a small account can borrow:**
1. **Capacity edges:** strategies too small for a fund. ORB on Stocks in Play is one, because
   one small stock's opening range can't absorb $100M. It's the best intraday candidate here.
2. **Execution:** auctions (MOO/MOC fill at a single print, with no spread to cross),
   stop-limit entries, and measured fills. Slippage moved ORB's Sharpe more than any parameter
   did.
3. **Reversal done the way the papers do it** (untested): measure the move against the sector,
   trade only moves without news ([Chan, *JFE* 2003](https://econpapers.repec.org/RePEc:eee:jfinec:v:70:y:2003:i:2:p:223-260);
   [Da, Liu & Schaumburg, *Mgmt Sci* 2014](https://www.newyorkfed.org/research/staff_reports/sr513.html)),
   and expect it to be stronger when VIX is high ([Nagel, *RFS* 2012](https://www.nber.org/papers/w17653)).
   It can be backtested on Massive daily data, using SEC 8-K filing dates to flag news. The
   costs need a $0-commission broker or larger positions. An LLM news/no-news label would be
   a natural addition, as a forward test only.
4. **Overnight vs intraday split** (untested): trade only at the opening and closing auctions
   (Lou, Polk & Skouras).

**Out of reach:** latency, queue position and maker rebates, depth-of-book history, cheap
borrow across thousands of names, market-neutral leverage, and breadth.

### Does a $0-commission broker fix the cost gap?
Mostly, for liquid large caps. A broker paid for order flow (Alpaca routes to Virtu, Citadel
Securities and Jane Street per its [Rule 606 report](https://files.alpaca.markets/disclosures/library/SEC+606a1+-+2026Q1.pdf))
doesn't mean a wider spread on small marketable orders. In 85,000 simultaneous market orders
([Schwarz, Barber, Huang, Jorion & Odean, *JF* 2025](https://papers.ssrn.com/abstract=4189239)),
the PFOF brokers' fills got *more* price improvement than IBKR Pro's exchange routing (about 27-47%
of the quoted spread vs 19%, figures as reported by Barron's). The big differences were between
brokers, because wholesalers price each broker's flow differently, and PFOF didn't explain them.
Wholesalers pay for retail flow because, on average, it doesn't predict short-term prices.
- **What changes:** with no per-order minimum and fractional shares, a $5k account can hold
  50+ names, so breadth comes back. A round trip in a mega cap costs part of the spread plus
  the SEC fee on the sell (~0.2 bps), which is close to what a fund pays to take liquidity.
- **What it doesn't fix:** sub-bp edges (the 12-EMA rule still lost at $0 because SEC fees
  alone exceeded its edge, research/ema_vwap), shorting (Alpaca: easy-to-borrow only, so no
  market-neutral book), and passive fills (no routing control, no rebates).
- **Fractional orders** are day orders only: market, limit, stop, stop-limit; no opening or
  closing auction orders ([Alpaca docs](https://docs.alpaca.markets/docs/fractional-trading)).
- **Unmeasured:** Alpaca wasn't in the Schwarz et al. study, and paper fills are simulated.
  Small live fills compared with the observer's IBKR NBBO at the same second would measure it.
  The owner's country's fees, margin and shorting at Alpaca are also unverified.

## "Why not let a model learn the weights?"

It can, and big funds do: [Gu, Kelly & Xiu 2020](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3159577)
trained neural nets on ~900 signals over 60 years. The problem is the ratio of signal to noise
to data:
- A good monthly stock signal has IC ≈ 0.03: 97% of the variation in next month's returns is
  noise.
- With 5 signals, 200 stocks and ~36 months of training, a fitted model mostly learns that
  noise and gives weights that swing from year to year. Estimated weights usually lose to
  plain equal weights out of sample, the same lesson as DeMiguel et al.'s "1/N".
- Gu-Kelly-Xiu's gains came from huge data (30,000 stocks × 720 months), not the model alone.

So `backtest/multifactor.py` fixes equal weights in advance and runs a walk-forward ridge
regression next to them as a pre-registered comparison. See
[multifactor.md](../multifactor/README.md) for how it did.

## Suggested next steps (from the session)
- A Kalshi/Polymarket gap logger (free APIs, records executable after-fee gaps and resolution
  wording) and a historical funding-rate check for cash-and-carry. Both measure before trading.
  Not started.
- SEC fundamentals loader, multi-factor composite, Lazy Prices, risk-parity sleeve: built
  2026-09-29. Results in [multifactor.md](../multifactor/README.md) and below.
