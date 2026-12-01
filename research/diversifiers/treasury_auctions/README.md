# The Treasury auction cycle in IEF and TLT (2026-11-24)

**Verdict: dead. The effect was real after the paper and has since faded away.** Around
nominal 30-year bond auctions, TLT fell in the 5 sessions up to the auction and rose in the 5
after. The post-minus-pre gap was 97 bps per auction in 2009-13 (t 2.5) and 46 bps in 2014-19
(t 1.9), both out of sample for [Lou, Yan & Zhang (*RFS*
2013)](https://doi.org/10.1093/rfs/hht034). It fell to 8 bps in 2020-26 (t 0.3). Around
10-year auctions IEF never showed much (3-20 bps, t <= 1). The pre-registered long/short
timing rule (T1) made 1.6% a year net from 2002, Sharpe 0.10 (t 0.5): 0.41 in 2002-14 and
-0.15 in 2014-26. So it fails D1. The long/flat version (T2) fails as well. It is
uncorrelated with everything (0.02 with the book, 0.00 with TLT itself for T1), but there's
no longer an edge to add.

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.treasury_auctions`
(`diversifiers/treasury_auctions.py`). Calendar: U.S. Treasury Fiscal Data API
`auctions_query`, 2,030 note/bond auctions 2001-2026, TIPS and FRNs excluded.

| Variant | CAGR | Sharpe | t | Gross/yr 2002-08 | Gross/yr 2009+ (t) | @1bp / @5bp | Days active | Corr book | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| **T1 long/short timing (primary)** | 1.6% | 0.10 | 0.48 | 1.2% | 4.1% (1.88) | 0.17 / -0.13 | 47% | 0.02 | **dead** (D1: h2 -0.15) |
| T2 long/flat, post windows | 0.7% | -0.04 | -0.19 | 2.7% | 1.1% (0.67) | 0.01 / -0.19 | 25% | 0.05 | dead |
| T1 IEF leg | 0.3% | -0.15 | -0.74 | 1.3% | 1.4% (1.21) | | | | reported |
| T1 TLT leg | 1.4% | 0.10 | 0.47 | -0.1% | 2.7% (2.14) | | | | reported |

**Event study** (post minus pre window return per auction):

| | 2002-08 | 2009-13 | 2014-19 | 2020-26 |
|---|---|---|---|---|
| IEF, 10-year auctions | +17 bps (t 0.9, n 49) | +20 (t 1.0) | +3 (t 0.3) | +14 (t 1.0) |
| TLT, 30-year auctions | -24 (n 6; reissued from 2006) | **+97 (t 2.5)** | **+46 (t 1.9)** | +8 (t 0.3) |

**What it means**
- A published, well-explained, out-of-sample effect still decayed to nothing within about a
  decade. Dealers and hedge funds now pre-position for auctions. Since 2020, TLT has been weak
  on both sides of the auction (pre -37 bps, post -29 bps): the rate-rise regime swamps the
  cycle.
- Bond-calendar trades are ideal diversifiers in principle: zero correlation, no equity tail.
  This one just doesn't pay anymore.
