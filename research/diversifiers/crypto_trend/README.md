# Crypto trend (BTC, ETH) as a diversifier (2026-11-24)

**Verdict: downgraded to inconclusive (2026-11-24, after addendum B). BTC trend passed the
pre-registered rules, but the paper's own rule fails them, and both are negative out of
sample.** The long/flat BTC rule (moving-average ensemble, 25% vol target, no leverage, 0.25%
per side) made 30.8% a year at Sharpe 1.30 (t 4.4) from 2015, with a -27% worst drawdown
against buy-and-hold's -83%. Its correlation with the book is 0.11, and it lifts the book in
both halves. **But nearly all of that is 2015-2020.** By three-year block the Sharpe is 2.41,
1.43, 0.68, then 0.29 in 2024-26. Replicating [Zarattini, Pagani & Barbon
(2025)](https://ideas.repec.org/p/chf/rpseri/rp2580.html)'s exact Donchian "Combo" reproduces
their headline (Sharpe 1.71 vs their 1.58, 2015 to 2025-03). It is 0.96 correlated with our
rule, yet as an implementable sleeve it makes Sharpe **-0.01 in 2020-26**, failing D1. Since
the paper's sample ended (2025-03-20), it has lost money in every version (-0.47 at the paper's
own timing, -1.12 implementable). Against the 2021+ stack, BTC trend changes nothing (1.72 ->
1.71). Adding ETH makes it worse (tail beta 0.43).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.crypto_trend` (`diversifiers/crypto_trend.py`).
Book = V3 minus RSI(2), $15k, $0 commission. Sharpe is net of T-bills.

| Variant | From | CAGR | Sharpe | t | h1 / h2 | Vol | Max DD | Corr book d / w | Tail beta | Book -> +cand (h1, h2) | Stack 1.72 -> | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **V1 BTC trend** | 2015-04 | 30.8% | **1.30** | 4.43 | 1.95 / 0.44 | 20.7% | -27% | 0.11 / 0.10 | 0.25 | 0.70/0.49 -> 1.49/0.63 | 1.71 | **candidate** |
| V2 BTC+ETH trend | 2018-05 | 17.9% | 0.90 | 2.63 | 1.41 / 0.37 | 16.7% | -22% | 0.18 / 0.19 | **0.43** | 0.60/0.59 -> 1.12/0.75 | 1.66 | dead (D2) |
| C1 BTC buy-and-hold | 2014-09 | 50.5% | 0.92 | 3.22 | 1.10 / 0.71 | 65% | -83% | 0.20 / 0.18 | 2.30 | 0.64/0.59 -> 1.03/0.75 | 1.59 | control |
| C2 BTC vol target only | 2014-12 | 29.4% | 0.98 | 3.38 | 1.36 / 0.56 | 28% | -48% | 0.21 / 0.20 | 0.97 | 0.66/0.57 -> 1.16/0.71 | 1.62 | control |

Cost sensitivity for V1: Sharpe 1.35 at 0.10% per side and 1.21 at 0.50%, so fees aren't the
issue. It is invested on 75% of days at an average weight of 27% of its own capital.

**Calendar years** (V1 / BTC / SPY / book): 2018 -14% / -74% / -5% / -2%; 2022 -18% / -64% /
-18% / -7%; 2025 -7% / -6% / 18% / 19%; 2026 to date 0% / -30% / 7% / 0%. Full table:
[yearly.csv](yearly.csv).

**Why the trend filter is what diversifies.** Buy-and-hold BTC has a decent Sharpe (0.92) but
falls hard with the book on its bad days (tail beta 2.3). Vol targeting alone (C2) halves the
drawdown but still has tail beta 0.97. Only the trend filter takes the tail beta to 0.25,
because it is usually out of BTC by the time stocks are in a drawdown. 2022 is the exception:
it still lost 18% alongside SPY's -18%.

**How to read it.**
- The pass rests mostly on 2015-2020, when BTC trended hard. The 2024-26 Sharpe of 0.29 is not
  significantly different from zero. That decay fits a maturing market that now trades more
  like a high-beta tech asset.
- **Implementation:** at the fixed budget the position is small, about 5% of a $15k account
  ($750) on average. That is enough for spot BTC ETFs (IBIT, FBTC; $0 commission at Alpaca,
  Tiered at IBKR) or Alpaca/Paxos spot. The ETFs only trade in US hours, so weekend moves can't
  be acted on until Monday. One caveat for an international owner: some non-US residents (EU
  retail in particular, under PRIIPs/KID rules) can't buy US-listed ETFs. Check before relying
  on IBIT.
- **What would make it a real candidate:** forward data. A paper sleeve at the fixed budget,
  judged after 12 months against its 2024-26 Sharpe, is cheap to run.

**Not tested** (protocol fixed the variants): other lookbacks, altcoin baskets, shorting, and
the paper's Donchian ensemble itself (its exact lookbacks couldn't be verified; see
[Zarattini, Pagani & Barbon 2025](https://ideas.repec.org/p/chf/rpseri/rp2580.html)).

## Addendum A: trading only in US sessions (spot BTC ETFs)

Rules fixed before running ([protocol.md](protocol.md), addendum A). Spot BTC ETFs trade only
at NYSE closes, so weekend and holiday signals wait for the next session, while the position
earns BTC's 24/7 return in between.

| Implementation | CAGR | Sharpe | t | Max DD | h1 / h2 | 2024-26 |
|---|---|---|---|---|---|---|
| V1 as tested (trades any day, 0.25% per side) | 30.8% | 1.30 | 4.43 | -27% | 1.95 / 0.44 | 0.29 |
| US sessions only, 0.25% per side | 30.7% | 1.28 | 4.37 | -28% | 1.90 / 0.47 | 0.34 |
| US sessions only, 2 bps (ETF spread, $0 commission) | 32.7% | 1.35 | 4.62 | -27% | 1.95 / 0.58 | 0.47 |

The restriction costs almost nothing, and ETF-level costs help a little. IBIT's daily returns
correlate 0.88 with BTC-USD's since 2024; the gap is the timing difference between the 16:00
ET ETF close and the 20:00 ET crypto candle. So the candidate can be run with an ordinary
stock order once a day, through IBIT or FBTC, at $0 commission. The fading edge is the open
question, not the plumbing.

## Addendum B: the paper's own Donchian Combo rule

Rules taken from the paper's PDF and fixed before running ([protocol.md](protocol.md),
addendum B). There are 9 Donchian lookbacks (5 to 360 days); a position opens on a new n-day
closing high and closes below a ratcheting midpoint stop. Sizing is 25% / 90-day vol per model,
averaged across models. Code: `uv run python -m horizon_trader.diversifiers.crypto_donchian`.

| Variant | Paper-style Sharpe, 2015 to 2025-03 (CAGR) | Excess Sharpe, full | To 2025-03 | **After 2025-03 (out of sample)** | 2024-26 | Verdict |
|---|---|---|---|---|---|---|
| Paper, Table 1 (Combo, no costs) | 1.58 (30%) | | | | | reference |
| B1 replication: paper timing, 2x cap, gross | 1.71 (32%) | 1.34 | 1.54 | **-0.47** (-1.7%/yr) | 0.29 | can't pass |
| **B2 implementable: next close, 1x, 0.25%** | 1.58 (30%) | 1.18 | 1.43 | **-1.12** (-8.0%/yr) | 0.10 | **dead** (D1: halves 2.02 / -0.01) |
| B2 at ETF cost (2 bps) | 1.62 (31%) | 1.24 | 1.48 | -0.98 | 0.19 | reported |

B2: correlation with the book 0.11 (weekly 0.09), tail beta 0.20. It lifts the book from 0.88
to 1.67 in 2015-20 but only from 0.50 to 0.53 in 2020-26. The 2021+ stack goes from 1.72 to
1.65. Daily correlation with our MA-ensemble V1 is 0.96.

**What changes:** the replication works, so the paper's in-sample result is real data, not an
error. But the two near-identical rules disagree about whether 2020-26 had any edge (0.44 vs
-0.01), and both lost after the paper's sample. A fair reading is that BTC trend was a large
edge in crypto's early years that has decayed to roughly zero, as published crypto anomalies
tend to. **Status: inconclusive.** A paper sleeve would still be cheap and informative, but
its expected Sharpe should be taken as near zero, not 1.3. Don't size it from the backtest.
