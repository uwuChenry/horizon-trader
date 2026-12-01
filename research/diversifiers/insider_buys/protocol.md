# Protocol: insider open-market purchases, SPY-hedged (written 2026-11-24, before downloading the data)

**Idea.** Insiders who buy their own stock on the open market know something. Sales happen for
many reasons (taxes, diversification), but purchases mostly happen for one.
- [Cohen, Malloy & Pomorski, *JF* 2012, "Decoding Inside
  Information"](https://corpgov.law.harvard.edu/2012/02/03/decoding-inside-information):
  opportunistic insider trades earn about 82 bps a month.
- Purchases by several insiders at once ("cluster buys") are the classic stronger signal.

Unlike Congress (32-day median disclosure lag, [congress](../../congress/README.md)), Form 4 is
due within 2 business days. The roadmap ranked this #2. An event-driven, SPY-hedged book should
be close to uncorrelated with the book.

**Data.** SEC "Insider Transactions Data Sets" (Forms 3/4/5 as tables), quarterly, 2021Q3 to
2026Q2 (the latest published). Kept: non-derivative transactions with code **P** (open-market
or private purchase) on Forms 4 and 4/A, from SUBMISSION (filing date, issuer CIK and trading
symbol), REPORTINGOWNER (owner CIK and relationship) and NONDERIV_TRANS (shares, price). An
amendment only counts if its original isn't in the data.

**Universe.** Issuers whose trading symbol is a US common stock in Massive and ranks in the top
500 by 21-session dollar volume at the previous month-end (liquid names; the owner prefers large
caps, but the top 200 has too few purchases). Prices: Massive daily, split-adjusted, price only,
2021-11 to 2026-11.

**Timing.** A filing is usable at the **open of the second session after its filing date**. That
is conservative: filings come in until 22:00 ET, and EDGAR's daily files arrive overnight.
Positions are held for 21 sessions, entered at that open and exited at the close of the 21st
session.

**Strategies (fixed):**
- **I1 cluster buys (PRIMARY):** an event fires on the filing date when at least 2 distinct
  reporting owners have filed code-P purchases in the issuer within the trailing 30 calendar
  days, and the issuer had no event in the previous 90 days.
- **I2 large single purchases:** any code-P purchase by an officer or director (not a 10%
  holder alone) worth >= $100k in one filing. One event per issuer per 30 days.

Book: equal weight across held names, 1x long, hedged by shorting SPY at the same notional. Flat
when nothing is held.

**Costs.** $15k, $0 commission. Stocks 3 bps per side (opening auction plus mid-cap spreads),
SPY 1 bp, SEC/FINRA on sells, 0.5%/yr borrow on the SPY short. Sensitivity: 1 and 10 bps.

**Pass.** Umbrella D1-D3 on **I1**. I2 is reported. Also reported: event counts, the mean
21-session SPY-adjusted return per event (t), and a top-200-only version of I1.
