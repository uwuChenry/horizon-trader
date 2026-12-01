# Protocol: off-the-shelf diversifier ETFs (written 2026-11-24, before running)

**Question.** Can the book simply buy its diversification? Any homemade diversifier has to beat
holding one of these funds.

**Funds (fixed list, chosen by category before looking at results).** Each is bought and held,
with dividends reinvested (yfinance adjusted closes). The sample starts at each fund's
inception:

| Fund | Category | Inception |
|---|---|---|
| DBMF | managed futures (SG CTA index replication) | 2019-05 |
| KMLM | managed futures (KFA Mount Lucas trend) | 2020-12 |
| WTMF | managed futures (WisdomTree) | 2011-01 |
| CTA | managed futures (Simplify) | 2022-03 |
| BTAL | anti-beta: long low-beta, short high-beta US stocks | 2011-09 |
| MNA | merger arbitrage | 2009-11 |
| QAI | hedge-fund replication | 2009-03 |
| TAIL | tail-risk hedge (Treasuries + S&P puts) | 2017-04 |
| PUTW | S&P put-writing | 2016-02 |
| RPAR | risk parity | 2019-12 |
| UUP | long US dollar index (futures) | 2007-03 |

**Cost:** 5 bps once to buy. Holding costs are already in the fund's price.

**Rules:** the umbrella D1-D3 (`../protocol.md`). No variants.
