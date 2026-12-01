# Overnight-only holding of gold and Treasury ETFs (2026-11-24)

**Verdict: dead as a strategy. The effect is real, but trading it costs too much.** Since 2004,
GLD has earned **all of its return overnight**: +10.8% a year from the close to the next open,
and 0.0% from the open to the close. That holds in both halves (overnight 8.0% / 13.6%,
intraday 1.5% / -1.6%), so the claim that gold rises in Asian and London hours and drifts in
New York holds up. Harvesting it means two auction fills every session. At the pre-registered
1 bp per fill that costs about 5% a year: the overnight-only sleeve makes 4.5% a year at Sharpe
0.31 (t 1.4), below GLD buy-and-hold in both halves. It fails D3 (the book's 2008-17 Sharpe
falls from 0.81 to 0.68). Before costs its Sharpe is 0.69, above buy-and-hold's 0.47-0.59; at 2
bps per fill it is -0.08. Treasuries show no such split: TLT's and IEF's overnight-only sleeves
lose (Sharpe -0.58 and -1.01).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.overnight_assets`. Dividend-adjusted yfinance opens
and closes.

| ETF | From | Overnight %/yr (h1 / h2) | Intraday %/yr (h1 / h2) | B&H Sharpe h1 / h2 | Overnight sleeve Sharpe (h1 / h2) | @0bp / @2bp | Verdict |
|---|---|---|---|---|---|---|---|
| **GLD (primary)** | 2004-11 | **+10.8%** (8.0 / 13.6) | **0.0%** (1.5 / -1.6) | 0.47 / 0.59 | 0.31 (0.17 / 0.46) | 0.69 / -0.08 | **dead** (D3, below B&H) |
| TLT | 2002-07 | +1.0% (2.9 / -1.0) | +3.5% (4.9 / 2.1) | 0.56 / -0.07 | -0.58 | -0.07 / -1.10 | reported |
| IEF | 2002-07 | +1.8% (2.4 / 1.2) | +1.9% (3.4 / 0.3) | 0.80 / -0.08 | -1.01 | 0.04 / -2.06 | reported |

GLD overnight sleeve: correlation 0.27 with the book (gold is in its risk-parity leg), tail beta
0.29.

**What it means**
- The day/night split in gold is one of the cleanest stylized facts in this project. It is
  stable across both halves of 22 years. It isn't tradable as a daily round trip at retail
  costs unless fills are well under 1 bp. GLD's spread is about 1 cent on a $300-400 share,
  roughly 0.3 bp, so with true auction fills it is borderline. That would need measuring on
  real MOC/MOO fills before anyone believes it.
- A cheaper use of the same fact: when the book buys or sells GLD, do it at the close (MOC)
  rather than the open. The overnight gap then works for new buys, and sells avoid the weak
  intraday session. That isn't tested here.
