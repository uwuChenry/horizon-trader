# Insider open-market purchases, SPY-hedged (2026-11-24)

**Verdict: dead. Insider buying in liquid US stocks didn't beat SPY over the following month in
2021-2026.** From 66,871 Form 4 open-market purchase filings (SEC Insider Transactions Data
Sets, 2021-07 to 2026-03), the 301 cluster-buy events (at least 2 insiders buying within 30
days) among the 500 most liquid stocks returned -0.58% vs SPY over the next 21 sessions
(t -0.73). The SPY-hedged book lost 5.4% a year (Sharpe -0.21). Large single purchases by
officers or directors (>= $100k, 936 events) returned +0.23% (t 0.54). Restricted to the top
200, cluster buys made Sharpe 0.43, but on only 96 events with a per-event mean of +0.16%
(t 0.19), and it was negative in the first half: noise. Short of an edge, all three are
uncorrelated with the book (0.01-0.13).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.insider_buys`. Data: 19 quarterly zips (about
200 MB) in `data/sec/form345/`; 2026Q2 isn't published yet. **Deviation:** Form 4/A amendments
were dropped, because these tables can't link them to their originals and most duplicate one.
Entry at the open of the 2nd session after the filing date, 21-session hold, SPY hedge, 3 bps
per side.

| Variant | Events | Mean 21-session excess (t) | CAGR | Sharpe | h1 / h2 | @1bp / @10bp | Corr book | Verdict |
|---|---|---|---|---|---|---|---|---|
| **I1 cluster buys, top 500 liquid (primary)** | 301 | -0.58% (-0.73) | -5.4% | **-0.21** | -0.04 / -0.34 | -0.19 / -0.28 | 0.05 | **dead** |
| I2 officer/director purchase >= $100k | 936 | +0.23% (0.54) | -0.6% | -0.21 | -0.08 / -0.34 | -0.17 / -0.31 | 0.13 | reported |
| I1 cluster buys, top 200 only | 96 | +0.16% (0.19) | 11.2% | 0.43 | -0.04 / 0.90 | 0.45 / 0.37 | 0.01 | reported |

**What it means**
- Disclosure speed doesn't rescue it: with 2-day filing, insider buys in liquid names still
  didn't predict the next month. The academic effect (Cohen-Malloy-Pomorski's 82 bps a month)
  lives mostly in small, illiquid stocks and in older data. It also needs separating
  "opportunistic" from "routine" insiders, which takes 3+ years of each insider's history.
  That would mean the 2018-2020 data sets, a natural next step only if the owner wants it.
- Like Congress copying ([congress](../../congress/README.md)), the public signal reaches
  liquid stocks too late or too weakly to trade.
