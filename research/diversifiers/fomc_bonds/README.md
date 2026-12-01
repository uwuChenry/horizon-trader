# Treasuries held only around FOMC meetings (2026-11-24)

> **Promoted to candidate by the owner, 2026-11-24.** Re-scored
> ([../rescore/README.md](../rescore/README.md)) with financing charged only while it holds (D1)
> and on the overlay (D3), F1 passes every rule: Sharpe 0.60 / 0.47 by half, t 2.35, D3
> 0.81/0.65 -> 0.98/0.75. The re-score's own cap would have kept it at inconclusive, because the
> D1 fix was prompted by this result. The owner overrode that cap after seeing the re-score.
> Treat it as a candidate on weaker footing than month-end Treasuries:
> - the pass depends on a rule fixed after its first result;
> - its 15 windows in 2025-26 averaged only +1.1 bps.
>
> The forward test decides it. The first window is a buy at the close on 2026-12-07; the
> umbrella README gives the judging rule.

**Original verdict (before the re-score): inconclusive. It fails the rule as registered, but the
effect replicates out of sample, and it is the strongest lead in this study.** Holding IEF only for the three sessions
around each scheduled FOMC announcement (t-1, t, t+1; 8 meetings, about 24 sessions a year)
earned **+19.2 bps per window from 2002 to 2019 (t 2.6)**. In Hillenbrand's sample, that is a
replication. It earned **+20.8 bps per window from 2020 to 2026 (t 1.8)**, after his sample
ended, through the worst bond bear market in decades. Outside the windows IEF averaged +4.5 and
then -2.0 bps per 3 sessions. TLT shows the same split: +36 and +32 bps per window, while it
fell 6.7% a year outside the windows from 2020. The sleeve is uncorrelated with the book (0.08,
tail beta 0.00). Added at half the book's volatility, it lifts the book's Sharpe in both halves
(0.81 -> 1.00 and 0.65 -> 0.81), and the 2021+ stack from 1.72 to 1.79. **It fails D1 as
registered** (half-2 Sharpe -0.52), because that rule charged the T-bill rate on all 252 days
while the sleeve is in cash on 228 of them. Charging financing only while it holds IEF (at
T-bill rate or T-bill + 1.5% margin) gives Sharpe 0.55-0.61 overall, 0.53-0.59 and 0.59-0.65 by
half, and 0.51-0.57 from 2020. That re-scoring is post hoc (amendment 2 in
[../protocol.md](../protocol.md)), so it can make this a lead, not a pass.

Rules written first: [protocol.md](protocol.md). Dates: 199 scheduled FOMC statement dates,
2002-2026, from the Federal Reserve's meeting calendars ([fomc_dates.csv](fomc_dates.csv);
unscheduled moves excluded; 2020 has 7 because the March meeting was replaced). Spot-checked
against known dates. Code: `uv run python -m horizon_trader.diversifiers.fomc_bonds`.

**Per-window returns** (sessions t-1 .. t+1, IEF and TLT total return):

| | Windows | Mean per window (t) | Hit rate | Outside-window mean per 3 sessions |
|---|---|---|---|---|
| IEF 2002-2019 (in Hillenbrand's sample) | 140 | **+19.2 bps (2.56)** | 58% | +4.5 bps |
| IEF 2020-2026 (out of sample) | 54 | **+20.8 bps (1.75)** | 54% | -2.0 bps |
| TLT 2002-2019 | 140 | +36.1 bps (2.39) | 57% | +5.8 bps |
| TLT 2020-2026 | 54 | +31.5 bps (1.32) | 57% | -7.1 bps |

**The sleeve** (IEF, 2 bps per side, about 16 trades a year):

| Scoring | Sharpe full | Half 1 / half 2 | From 2020 | Verdict |
|---|---|---|---|---|
| As registered (T-bill subtracted every day, idle cash earns 0) | 0.08 | 0.57 / **-0.52** | -0.65 | dead (D1) |
| Post hoc: financing at T-bill only while held | 0.61 | 0.59 / 0.65 | 0.57 | |
| Post hoc: financing at T-bill + 1.5% (margin) only while held | 0.55 | 0.53 / 0.59 | 0.51 | |
| D2 | corr book 0.08, weekly 0.12, tail beta 0.00 | | | passes |
| D3 (book + 1.56x sleeve) | 0.81/0.65 -> **1.00/0.81** | | | passes |

The window holds 45% of IEF's and 78% of TLT's total log return since 2002 on about 10% of
the days.

**What it means**
- One explanation, from Hillenbrand: FOMC communication repeatedly lowered expected future
  short rates, and markets took that news in during the announcement window. The 2020-26
  result says the window still carries a positive bond premium even when the trend in yields
  is up. The premium is paid for bearing announcement risk at a time when information arrives.
  That is a risk premium, and those decay more slowly than anomalies.
- **Practical shape:** about 8 trades a year (in at the close two sessions before the
  statement, out at the close the session after). It needs only 10% of the time in IEF, at
  $0 commission. As an overlay on a fully invested book it uses margin about 24 days a year.
- **What would make it a candidate:** forward data. It is the cheapest forward test in this
  study: 8 events a year, judged on the mean per-window return against zero. 2027's 8 meetings
  plus 2026-12-09 give a first read. Testing other windows (t-2..t+2, only t) would be
  data-mining and wasn't done.

## Robustness (reported, not a test; [robustness.txt](robustness.txt))

IEF's mean return per FOMC window, by block, next to a **placebo**: the same 3-session windows
shifted two weeks later, with no announcement.

| Block | Windows | Mean (t) | Hit rate | Placebo mean (t) |
|---|---|---|---|---|
| 2002-2006 | 36 | +4.6 bps (0.35) | 44% | +6.3 (0.84) |
| 2007-2010 | 32 | +42.1 (2.20) | 66% | +11.9 (1.04) |
| 2011-2014 | 32 | +7.9 (0.42) | 47% | -9.6 (-0.69) |
| 2015-2019 | 40 | +23.0 (2.52) | 72% | +15.0 (1.71) |
| 2020-2022 | 23 | +4.4 (0.27) | 43% | -2.6 (-0.17) |
| 2023-2026 | 31 | **+33.0 (1.97)** | 61% | -4.7 (-0.36) |
| **All placebo windows** | | | | **+3.6 (0.78)** |

- Positive in all six blocks, significant in three. It is weakest in the 2020-22 hiking shock
  and strongest since 2023.
- **Not a crisis artifact:** without 2008-09 the mean is +16.3 bps (t 2.65). Without the 10
  largest moves either way it is +14.1 bps (t 2.64). The median window is +18.9 bps.
- **Announcement-specific:** windows two weeks later earn +3.6 bps (t 0.78), about IEF's
  ordinary drift.

**Most recent: 2025-26 is flat.** The 15 windows averaged +1.1 bps (8 positive), against +33 bps
per window in 2023-24. In the same period the month-end windows averaged +16.4 bps (13 of 22
positive). One flat year is within noise for an effect this size, but it is the newest data.

**Where the flat stretch comes from** (checked 2026-11-25 on data to 11-24; post hoc, not a test):

| IEF bps per session | Session before (t-1) | Statement day (t) | Session after (t+1) | Window |
|---|---|---|---|---|
| 2002-19 (140 windows) | +8.3 | +6.0 | +4.9 | +19.2 |
| 2023-24 (16) | -5.2 | +50.5 | +17.3 | +62.9 |
| 2025-26 (15) | +12.8 | **-18.0** | +6.5 | +1.1 |

- **Only the statement day broke.** It was negative in 11 of 15 meetings, including all 7 in
  2026. Only one earlier 15-meeting stretch was that bad, the one ending in January 2009. The
  sessions around it kept their usual gains.
- **The statement day is when the news lands.** A loss means the Fed sounded more hawkish than
  bonds had priced. Example: 2025-10-29, IEF -65 bps, when the Fed cut but said a December cut
  was "not a foregone conclusion".
- **The rally happened outside the windows**, the reverse of Hillenbrand's pattern. IEF's total
  log return over 2025-26 was:
  - +6.2% in all, of which +0.2% in FOMC windows, +3.5% in month-end windows and +3.8% on other
    days;
  - against 2023-24: windows +9.9%, other days -9.5%.
- **The total is still within noise.** Per window, the standard deviation is about 91 bps, so 15
  windows have a standard error of about 23 bps. The shortfall against 2002-24 is 0.85 of that,
  and 26% of earlier 15-meeting stretches averaged this little.
- **Not acted on.** Dropping the statement day would be fitted to 15 windows; over 2002-19 it
  earned +6 bps. The frozen forward test judges the window as registered.

This is one of the two most robust patterns found in the diversifier study. It is still one asset, one
window choice, and an effect read about before testing (Hillenbrand), so forward data is the
next step, not more backtesting.

## Addendum A: the equity side (SPY in the same windows)

Fixed before running ([protocol.md](protocol.md), addendum A), scored with the financing-aware
D1 ([spy_addendum.txt](spy_addendum.txt)). **Dead, as the literature said.** SPY earned +33.7
bps per window in 2002-14 (t 1.3) but only +6.5 bps from 2015 (t 0.34), below the placebo
windows two weeks later (+21.3 bps). The sleeve's Sharpe is 0.19 / -0.10 by half, and it lowers
the book's Sharpe in both halves (0.81/0.65 -> 0.75/0.58). The pre-FOMC equity drift has faded
(Kurov, Wolfe & Gilbert 2021), while the Treasury window premium hasn't, which fits
Hillenbrand's account: the news at FOMC announcements is mostly about the path of rates.

## Addendum B: mechanism checks on gold and the dollar

Directional predictions fixed before running ([protocol.md](protocol.md), addendum B;
[mechanism.txt](mechanism.txt)). If FOMC windows deliver news that lowers expected US rates,
the dollar should fall and gold rise in the windows, by more than in placebo windows two weeks
later.

| Asset | Predicted | 2002-2019 window (placebo) | 2020-2026 window (placebo) | Result |
|---|---|---|---|---|
| IEF | up | +19.2 bps, t 2.56 (+6.4) | +20.8 bps, t 1.75 (-3.8) | confirms |
| UUP (dollar) | down | -10.2 bps, t -0.88 (+3.0) | -1.6 bps, t -0.13 (+2.3) | confirms, but weak (not significant) |
| GLD | up | +21.3 bps, t 0.85 (+28.5) | +12.6 bps, t 0.44 (+17.2) | **does not confirm** (below placebo) |

Partial support: the dollar moves the predicted way, gold doesn't stand out. The Treasury
effect rests mainly on its own robustness (every block, placebo +3.6 bps), not on a clean
cross-asset signature. That is one more reason to forward-test before sizing it.
