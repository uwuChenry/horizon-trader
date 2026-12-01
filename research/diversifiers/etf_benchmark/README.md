# Off-the-shelf diversifier ETFs against the book (2026-11-24)

**Verdict: you can't simply buy diversification. None of the 10 funds with data passes.** Most
fail on their own returns: managed futures (KMLM, WTMF, CTA), anti-beta (BTAL) and tail hedges
(TAIL) earned roughly nothing or less over their lives. The two with a real return don't
diversify. DBMF (Sharpe 0.55, t 1.5) is 0.37-0.42 correlated with the book and falls with it
on its worst days (tail beta 0.94). QAI and RPAR are 0.7 correlated. The one useful
observation is the **dollar (UUP)**: almost no return of its own (Sharpe 0.14, t 0.6), but
-0.27 daily and -0.32 weekly correlation with the book. That alone lifts the book's Sharpe from
0.73 to 0.88 over 2008-2026, in both halves. It is a hedge, not an edge. It sets the bar a
homemade diversifier has to clear.

Rules written first: [protocol.md](protocol.md) and the umbrella [../protocol.md](../protocol.md).
Code: `uv run python -m horizon_trader.diversifiers.etf_benchmark`. Book = V3 minus RSI(2),
$15k, $0 commission.

| Fund | Category | From | Sharpe | t | Sharpe h1 / h2 | Corr book d / w | Tail beta | Book -> +fund Sharpe (h1, h2) | Stack 1.72 -> | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| DBMF | managed futures (SG CTA) | 2019-05 | 0.55 | 1.50 | 0.77 / 0.29 | 0.37 / 0.42 | 0.94 | 0.68/0.70 -> 0.86/0.80 | 1.84 | dead (D2) |
| KMLM | managed futures (trend) | 2020-12 | 0.24 | 0.58 | 0.63 / -0.34 | 0.01 / 0.00 | 0.39 | 0.31/0.78 -> 0.62/0.76 | 1.70 | dead |
| WTMF | managed futures | 2011-01 | -0.02 | -0.10 | -0.47 / 0.29 | 0.30 / 0.32 | 0.23 | 0.74/0.69 -> 0.47/0.77 | 1.71 | dead |
| CTA | managed futures | 2022-03 | 0.15 | 0.33 | 0.30 / 0.03 | -0.11 / -0.11 | 0.53 | 0.37/0.45 -> 0.66/0.51 | 1.68 | dead |
| BTAL | anti-beta long/short | 2011-09 | -0.09 | -0.35 | 0.03 / -0.24 | -0.30 / -0.39 | -0.61 | 0.76/0.68 -> 0.75/0.72 | 1.72 | dead |
| MNA | merger arbitrage | 2009-11 | 0.19 | 0.77 | 0.35 / 0.00 | 0.35 / 0.39 | 0.55 | 0.90/0.60 -> 0.86/0.63 | 1.69 | dead |
| QAI | hedge-fund replication | 2009-03 | 0.31 | 1.30 | 0.54 / 0.10 | 0.68 / 0.75 | 0.60 | 1.11/0.53 -> 1.03/0.55 | 1.62 | dead |
| TAIL | tail-risk hedge | 2017-04 | -0.59 | -1.81 | -0.41 / -0.75 | -0.50 / -0.53 | -1.22 | 0.86/0.50 -> 0.82/0.27 | 1.41 | dead |
| RPAR | risk parity | 2019-12 | 0.07 | 0.17 | 0.02 / 0.12 | 0.68 / 0.71 | 0.88 | 0.66/0.68 -> 0.52/0.68 | 1.36 | dead |
| UUP | long US dollar | 2007-03 | 0.14 | 0.60 | 0.09 / 0.20 | -0.27 / -0.32 | -0.05 | 0.81/0.65 -> 0.89/0.88 | 2.08 | dead (t < 1) |
| PUTW | S&P put-writing | 2016-02 | - | - | - | - | - | - | - | no data (fund closed) |

"Stack" is the 2021+ book + ORB + QQQ noise (Sharpe 1.72, in-sample for the intraday
sleeves), with the fund added at half the stack's volatility. Sharpe is net of T-bills.

**What it means**
- **Managed-futures funds** were sold as the classic diversifier, but over these lives they
  either earned little (KMLM, WTMF, CTA) or, like DBMF, rode the same equity trend as the book
  in 2023-25. Their 2022 crisis gains are real but were not repeated. A homemade trend sleeve
  on currencies and commodities is still worth testing, since it can drop the equity legs those
  funds hold.
- **The dollar hedges the book.** The book's non-US equity, gold and commodity legs are all
  anti-dollar, so a long-dollar position offsets them. The gain comes from negative
  correlation, not from return. It depends on the dollar's long rally from 2011 to 2022 not
  turning into a long decline. Next to test: a dollar position that earns something, such as
  dollar trend or a currency sleeve.
- BTAL and TAIL show what a pure hedge costs: they cut risk, but negative returns cost more
  Sharpe than the hedge gives back.

**Protocol note:** D2 was written as |correlation| <= 0.3, which penalized UUP's negative
correlation. It was made one-sided for all later candidates (amendment 1 in
[../protocol.md](../protocol.md)). No verdict here changes: UUP's t of 0.6 is below 1 either way.
