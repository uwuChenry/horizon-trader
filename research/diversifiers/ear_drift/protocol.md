# Protocol: post-earnings drift by announcement return, market-neutral (written 2026-11-24, before running)

**Idea.** Prices keep drifting for weeks in the direction of the market's initial reaction to
earnings. [Brandt, Kishore, Santa-Clara & Venkatachalam 2008, "Earnings Announcements are Full
of Surprises"](https://papers.ssrn.com/abstract=909563): drift after the announcement return
(EAR) is larger than after accounting surprises and hasn't faded like SUE-based PEAD.
[Martineau 2022](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3111607) argues drift is
gone in large caps, so the prior is low. It is cheap to test: the 8-K Item 2.02 event sessions
are already parsed ([earnings_premium](../earnings_premium/README.md)), and this test uses
actual dates *after* they happen.

**Rule.**
- Universe: the point-in-time top 200, membership at the event session.
- EAR = the stock's 2-session return over sessions E and E+1, minus SPY's over the same two
  sessions. E is the 8-K session (next session if filed at or after 16:00 ET).
- Classification at the close of E+1: compare the EAR with all universe EARs of the previous
  365 days, so the threshold is known at the time. Top 20% means long, bottom 20% means short;
  this needs at least 200 prior EARs.
- Position: entered at the close of E+2 (an MOC order decided the evening before) and held for
  sessions E+3 .. E+22, 20 sessions.
- Book: equal weight across held longs (1x) and held shorts (1x), dollar neutral. When one side
  is empty, that side is SPY. Daily rebalanced to equal weight.

**Costs.** $15k, $0 commission. Stocks 2 bps per side, SPY 1 bp, SEC/FINRA on sells, 1%/yr
borrow on the short side. Sensitivity: 0 and 5 bps.

**Pass.** Umbrella D1-D3. One variant. Also reported: the mean 20-session SPY-adjusted return
of long and short events, separately.
