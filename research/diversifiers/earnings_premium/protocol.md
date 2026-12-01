# Protocol: earnings announcement premium, SPY-hedged (written 2026-11-24, before running)

**Idea.** Stocks earn more around their scheduled earnings announcements, as compensation for
announcement risk and because attention-driven buying arrives beforehand.
- [Frazzini & Lamont 2007](https://papers.ssrn.com/abstract=986940): long the expected
  announcers of the month, short the rest, about 7%/yr. Stronger among large firms.
- [Barber, De George, Lehavy & Trueman, *JFE* 2013](https://doi.org/10.1016/j.jfineco.2013.02.017):
  the premium exists around the globe.
- [Savor & Wilson, *JF* 2016](https://doi.org/10.1111/jofi.12361): announcers carry systematic risk.

This was ranked #4 in the strategy survey and #3 on the roadmap, and never tested.

**Point-in-time announcement dates.** Actual dates come from SEC 8-K filings that report Item
2.02 (results of operations), from the cached EDGAR submissions of all 353 CIKs ever in the
top 200. The event session is the filing day if it was accepted before 16:00 ET, otherwise the
next session. 8-K dates are only known after the fact (roadmap correction, 2026-10-01). So the
strategy uses the **predicted** date: the event session 364 days after an actual event one
year earlier (Frazzini-Lamont's rule, same weekday). That is known a year in advance. A stock
with no event 330-400 days ago has no prediction.

**Universe.** The point-in-time 200 largest US common stocks (Massive caps, previous
month-end), 2021-11 to 2026-11. Prices are split-adjusted daily closes, price only.

**Strategies (fixed):**
- **E1 daily window (PRIMARY):** hold stock i from the close of P-5 to the close of P+1, where
  P is its predicted event session. That is 6 sessions of returns: P-4 through P+1. The long
  book is equal weight across all held names, 1x when any are held, flat otherwise. It is
  hedged by shorting SPY at the same notional. Trades at closes: the predicted date is known a
  year ahead, so MOC entries are fine.
- **E2 monthly (Frazzini-Lamont):** at each month-end, long the universe stocks with a
  predicted event next month and short the universe stocks without one, equal weight, 1x per
  side. Traded at the next open, held a month.

**Costs.** $15k, $0 commission. Single stocks 2 bps per side (auction orders), SPY 1 bp. SEC
and FINRA on sells, 1%/yr borrow on the short leg (SPY or stocks). Sensitivity: 0 and 5 bps.

**Pass.** Umbrella D1-D3 on **E1**. E2 is reported; if it would pass alone, it is a lead.
Also reported: mean market-adjusted return per event window, the share of actual events that
fall inside the predicted window (how good the 52-week rule is), and the return of a
hindsight version that uses actual dates. That last one is not tradable: it shows what better
calendar data would be worth.
