# Re-scoring every diversifier study under the corrected rules (2026-11-24)

**Verdict: 2 of 44 variants change status, and the one candidate holds.**
- **FOMC window:** IEF in the 3 sessions around FOMC statements now passes every rule (t 2.35).
  The pre-registered cap would keep it at "inconclusive"; the owner promoted it to candidate
  after seeing this re-score (2026-11-24).
- **Weekly within-industry reversal (R2):** moves from dead to inconclusive by the rules
  (t 1.16). It stays dead in the write-up, because its pre-registered replication on the next
  liquidity tier is still negative after re-scoring.
- **Month-end Treasuries:** still the only candidate (t 2.73). The stricter overlay test lowers
  its gain a little, 0.81/0.65 -> 1.12/0.72 by half, down from 1.15/0.80.

Everything else stays dead. The fixes mostly remove a T-bill charge from dollar-neutral books
whose gross edges were already zero or negative, or add a financing charge to always-long
funds that already failed on correlation.

Rules, written before the run: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.rescore` (add `--cash-aware-book` for the second
pass). Full table: [rescore.csv](rescore.csv), and [rescore_cash_aware_book.csv](rescore_cash_aware_book.csv)
against the cash-aware book.

## What was wrong

1. **D2 was two-sided.** A negative correlation counted against a candidate. Fixed by
   amendment 1; it affected only the ETF benchmark and changed no verdict.
2. **D1 charged the T-bill rate on every day.** That included days a sleeve held only cash, and
   that cash earned nothing in the simulator. It penalized calendar sleeves and the
   dollar-neutral books. Amendment 2 fixed it, but only for studies run after fomc_bonds.
3. **D3 added the candidate's raw return to the book with no financing.** It treated the
   overlay's borrowing as free, which flattered funds and crypto. Amendment 3 fixes it: D3 adds
   the candidate net of long exposure x (T-bill + 1.5%).

## The changes

| Variant | As registered: D1 h1/h2, D3, t, status | Re-scored: D1 h1/h2, D3, t, status | After the cap |
|---|---|---|---|
| fomc_bonds F1 (IEF, 3 sessions around FOMC) | 0.57 / **-0.52**; 0.81/0.65 -> 1.00/0.81; t 0.34; dead | 0.60 / 0.47; 0.81/0.65 -> 0.98/0.75; t 2.35; candidate | inconclusive by the cap (amendment 2 was prompted by this result); **candidate** by the owner's override, 2026-11-24 |
| st_reversal R2 (weekly, within industry) | 0.80 / 0.02; 0.25/0.63 -> 0.65/0.63; t 0.78; dead | 1.00 / 0.18; same; t 1.16; inconclusive | inconclusive by the rules; **dead** in the write-up (see below) |

**Month-end Treasuries, the candidate.** It was already scored under amendment 2. With overlay
financing in D3 the half-by-half gain is 0.81/0.65 -> 1.12/0.72, down from 1.15/0.80. It still
passes, at t 2.73.

**R2 stays dead in the write-up.**
- **Its next-tier check still fails.** The study pre-registered a check on the next liquidity
  tier (ranks 301-600). Re-scored the same way, with no T-bill charge, that check still loses
  in the second half: Sharpe 1.01 / -0.49 (raw) and 1.14 / -0.40 (within industry), in the
  "tier 2" rows of [rescore_cash_aware_book.csv](rescore_cash_aware_book.csv).
- **It fails D3 against the cash-aware book** (second half 0.70 vs the book's 0.71).
- **The payoff is one year.** The 2022-only result that killed it doesn't depend on the
  financing rule.

**Second pass: against the book with its idle cash in T-bills.** The book stream holds about
22% idle cash, and crediting it raises the book's own Sharpe. The pass is in
[rescore_cash_aware_book.csv](rescore_cash_aware_book.csv). The same verdicts come out:
- FOMC passes every rule (capped at inconclusive by the rules; promoted by the owner).
- Month-end Treasuries goes 0.82/0.72 -> 1.13/0.79.
- Everything else is dead.

In the combined table on this base, the book plus the Treasury calendar and dollar hedge goes
from 0.80 to 1.06 in 2008-26 (1.18 / 0.95 by half), and the 2021+ stack from 1.72 to 1.87
([../combined_cash_aware_book.csv](../combined_cash_aware_book.csv)).

## What barely moved

- **Bought funds (DBMF, KMLM, BTAL, ...)** are now charged T-bill + 1.5% as overlays, so their
  D1 and D3 get worse. They were dead on D2 (correlation) or D1 already. PUTW returned no data
  today (Yahoo: "possibly delisted"), so it is missing from the re-score; it was dead.
- **Crypto:** BTC trend V1 still passes D1-D3 mechanically (t 4.6). Its curated verdict stays
  inconclusive, because of the decay by block (2.41 -> 0.29). The paper's Donchian rule passes
  D1 now (h2 0.15), but it still fails D3 and lost after the paper's sample.
- **Dollar-neutral books** lose the wrong T-bill charge: their t-stats rise by 0.3-1.3. None
  reaches a pass. Each had a gross edge near zero or below: rebalancing, tug of war, earnings
  premium, EAR drift, insider buys, FX carry, dividend month, ETF momentum.
- **dollar_hedge** has its own tests and already paid margin interest, so it was not re-scored.
- **The combined table:** the Treasury calendar and FOMC legs already paid margin. The BTC leg
  did not, and now does. The BTC rows fall by 0.03-0.05 (2015-26, + FOMC + hedge + BTC: 1.23 vs
  1.25). The headline row is unchanged: book + Treasury calendar + dollar hedge, 2008-26 Sharpe
  0.76 -> 1.02.
