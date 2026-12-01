# Protocol: the Treasury auction cycle in IEF and TLT (written 2026-11-24, before running)

**Idea.** Treasury prices fall in the days before an auction and recover after, even though
the date and size are announced in advance. Dealers must absorb the new supply and end
investors arrive slowly. [Lou, Yan & Zhang, *RFS* 2013, "Anticipated and Repeated Shocks in
Liquid Markets"](https://doi.org/10.1093/rfs/hht034): a note's return before an auction is
8.89 bps lower (t 2.93) than its 5-day post-auction return. The paper's data end around 2008,
so **2009 on is out of sample**. A bond-calendar trade should be unrelated to the equity-heavy
book.

**Auction calendar.** U.S. Treasury Fiscal Data API, `auctions_query`: every note and bond
auction since 2001 (date, original term, reopening flag). TIPS are excluded. Kept: nominal
10-year note auctions (new issues and reopenings) and nominal 30-year bond auctions. The
regular schedule is published months ahead and each auction is announced about a week
before, so trading on it is not lookahead. Data run to the last auction reported (2026-10).

**Windows.** For auction session A (the auction closes at 13:00 ET):
- pre = the returns of sessions A-4 .. A (5 sessions, ending at the auction day's close),
- post = A+1 .. A+5.

**Strategies (fixed):**
- **T1 long/short timing (PRIMARY):** IEF -1 in the pre window and +1 in the post window of
  each 10-year auction. TLT -0.5 and +0.5 around each 30-year auction (about the same duration
  risk). Positions add when windows overlap. Flat otherwise. Trades at the close of the session
  before each window starts (MOC).
- **T2 long/flat:** only the post windows (+1 IEF, +0.5 TLT). No shorting needed.
- Reported only: the IEF and TLT legs separately; mean pre and post returns per auction, before
  vs from 2009.

**Costs.** $15k, $0 commission. 2 bps per side on traded notional (IEF and TLT quote about 1
bp wide; MOC orders), SEC/FINRA on sells, 0.5%/yr borrow on shorts. Sensitivity: 1 and 5 bps.

**Pass.** Umbrella D1-D3 on **T1**. In addition, T1's gross mean must be positive in both
2002-2008 and 2009-2026.
