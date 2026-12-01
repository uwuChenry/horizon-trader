# Protocol: month-end dollar flows from equity hedge rebalancing (written 2026-11-24, before running)

**Idea.** Foreign investors who hold US equities with the dollar hedged must resize their
hedges at month-end, at the London 4 p.m. WM/Reuters fix (11:00 New York). When US stocks have
risen relative to foreign stocks during the month, the hedges are too small, and they sell
dollars into the fix. When US stocks lagged, they buy. [Melvin & Prins, *Journal of Financial
Markets* 2015, "Equity hedging and exchange rates at the London 4 p.m.
fix"](https://doi.org/10.1016/j.finmar.2014.10.004) find this predictable month-end dollar
pressure. It is another benchmark-driven month-end flow, like the bond-index one that worked
in [month_end_treasuries](../month_end_treasuries/README.md), in a different market.

**Rule (one variant).**
- Signal at the close of T-2, where T is the month's last session: rel = SPY's month-to-date
  return minus EFA's month-to-date return (from the previous month-end close).
- Position over sessions T-1 and T: UUP x -sign(rel). Short the dollar after US
  outperformance, long after underperformance.
- Entered at the close of T-2, exited at the close of T (MOC).
- The fix is at 11:00 New York on T, so holding to T's close includes some post-fix reversal.
  Daily data can't do better, and that is a known handicap.

**Costs.** $15k, $0 commission. 3 bps per side (UUP quotes about 1 cent on about $28), SEC/FINRA,
1%/yr borrow when short. D1 financing-aware (amendment 2): T-bill + 1.5% on long exposure,
nothing charged on the short.

**Pass.** Umbrella D1-D3. Also reported: the mean window return conditional on the sign, before
vs from 2015, and the same window in a placebo month position (sessions T-11 .. T-10).
