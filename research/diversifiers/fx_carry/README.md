# G10 currency carry with CurrencyShares ETFs (2026-11-24)

**Verdict: dead, and not a diversifier anyway. Through these ETFs, currency carry lost money
and behaved like an equity bet.** Each month: long the two currencies whose ETFs paid the most
interest over the past year, short the two that paid the least (AUD, CAD, GBP, EUR, JPY, CHF vs
the dollar, via FXA/FXC/FXB/FXE/FXY/FXF). That lost 1.2% a year from 2008 (Sharpe -0.24, -42%
max drawdown), in both halves, including -28% in 2008. Its daily correlation is 0.59 with SPY
and 0.30 with the book, and it falls with the book on bad days (tail beta 0.34): high-yield
currencies like AUD are risk-on assets. It fails D1, D2 and D3. The long-only version (C2) is
no better (Sharpe -0.24, 0.43 correlated with the book).

Rules written first: [protocol.md](protocol.md). **Amendment 1, before any result:** FRED
refused connections, so the carry signal is each ETF's own trailing 12-month payout yield
instead of OECD interbank rates, with tied currencies sharing a leg's weight. That is the
carry actually harvestable through these ETFs, net of their 0.40% fees. It means EUR, JPY,
CHF and GBP all tied at zero for most of 2010-2021. Code:
`uv run python -m horizon_trader.diversifiers.fx_carry`.

| Variant | From | CAGR | Sharpe | t | h1 / h2 | Max DD | Corr book / SPY | Tail beta | 2008 / 2022 | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| **C1 long top 2 / short bottom 2 (primary)** | 2008-03 | -1.2% | **-0.24** | -1.03 | -0.27 / -0.22 | -42% | 0.30 / 0.59 | 0.34 | -28% / -4% | **dead** |
| C2 long top 2 only | 2008-03 | -1.2% | -0.24 | -1.04 | -0.25 / -0.23 | -41% | 0.43 / 0.52 | 0.34 | -22% / -9% | reported |

Most common long pair: AUD + CAD (93 of 225 months).

**What it means**
- Since 2008, G10 carry has been small (near-zero rates almost everywhere until 2022) and has
  crashed in risk-off episodes. As an ETF sleeve it adds equity-like risk with no return.
- With [etf_cta](../etf_cta/README.md) (currency trend lost) and
  [dollar_hedge](../dollar_hedge/README.md) (the dollar hedges the book), the currency lesson
  is consistent. Holding the dollar as a hedge is useful; trading currencies for a premium
  isn't, at least through ETFs.
