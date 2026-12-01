# Protocol: re-score every diversifier study under one corrected rule set

Written 2026-11-24, before the re-score was run. Owner's request: "re score everything in this
repo since there were scoring errors".

## The three scoring errors

1. **D2 was two-sided** (|corr| <= 0.3), so a negative correlation counted against a candidate.
   Fixed by amendment 1. Only the ETF benchmark was scored that way, and no verdict changed.
2. **D1 charged the T-bill rate on every day**, also on days a sleeve held only cash (its idle
   cash earned nothing in the simulations). This penalized calendar and partly invested sleeves.
   Amendment 2 fixed it for studies run after fomc_bonds only.
3. **D3 (and the reported 2021+ stack check) added the candidate's raw return to the book with no
   financing**, as if the overlay's borrowing were free. This flattered long sleeves that are
   invested most of the time, such as funds and crypto. It was found while preparing this
   re-score, not from any result. Amendment 3 fixes it: D3 adds the candidate net of the same
   financing charge as D1.

## What is re-run

Every variant that carried a verdict in the 21 studies scored with D1-D3, plus the reported
variants that come out of the same runs. All are rebuilt with the studies' own code and scored
twice:

- **As registered:** the settings each study was run with (amendment-2 exposure only for
  month_end_treasuries, nfp_bonds and fx_month_end; no overlay financing anywhere).
- **Re-scored:** amendments 1-3 together, with each sleeve's own financing:
  - **Long or partly invested sleeves:** charged long exposure held overnight x (T-bill + 1.5%)
    in D1 and in D3. This covers bought funds (exposure 1), crypto trend (the weight held), the
    ETF CTA (long legs only), SVXY carry, GLD overnight (held every night), the auction-cycle
    legs, and the FOMC, month-end and jobs-day windows.
  - **Intraday-only sleeves** (the QQQ-noise rule on TLT/GLD) hold nothing overnight, so their
    charge is zero.
  - **Dollar-neutral books** (rebalancing front-run, tug of war, reversal, earnings premium, EAR
    drift, insider buys, FX carry, dividend month, market-neutral ETF momentum) carry no
    financing charge. Their borrow fees are already in the returns.

## Status rules

These are unchanged: D1, D2 and D3 must all pass. Full-sample t >= 2 makes a candidate,
1 <= t < 2 is inconclusive and t < 1 is dead.

- **Downgrades apply in full.**
- **Upgrades are capped at "inconclusive"** for studies registered before amendment 2, since that
  fix was prompted by seeing a result (fomc_bonds).
- **Extra conditions in a study's own protocol still apply on top**, such as month-end's
  out-of-sample mean > 0 or a decay check. A curated verdict is revisited only where the
  mechanical status changes.

## Not re-scored

- **dollar_hedge:** it has its own three tests, and its margin interest was already charged.
- **The combined table:** its overlays were already financed at T-bill + 1.5%.
