# 1DTE SPY/QQQ debit spreads on the journal's daily call

**Verdict, round 1 (2026-11-24, back-of-envelope, not pre-registered; round 2 on ATM/ITM options with stops is below):** a capped 1:2 spread doesn't turn a
>50% direction call into easy profit, because the win rate and the reward:risk come as a pair. The
market prices a 1:2 one-day debit spread so it wins about a third of the time. A forecaster who
gets the next close's direction right 55% of the time therefore still loses with 1:2 spreads (-0.08R
per trade on SPY). It needs about **60% accuracy to break even and ~62% to beat holding SPY**. A
1:1 spread is more forgiving: it breaks even at about 51% and roughly matches SPY's CAGR at 53%.
That makes the real question whether the journal is right 53%+ of the time for years. So far it
has 13 days: 69% right, in a month when "always bearish" was right 65% of the time.

Question (owner, 2026-11-24): take the journal's 1-day SPY/QQQ direction and trade 1- or 2-DTE
options with capped risk, e.g. 1R risk for 2R reward. With a win rate above 50% that's profit, so
how does it compare with holding?

## The arithmetic and the catch

At 1:2, expectancy per trade = 2p - (1 - p) in R, where p is the spread's win rate. At p = 50%
that is +0.5R per trade, which would be enormous. The catch is that p is **not** the journal's hit
rate:

- A spread that pays 2 for 1 has to finish beyond a strike that is out of the money. You need the
  right direction **and** a big enough move.
- The market sets the debit so the payoff is fair. A 1:2 spread costs about a third of its width,
  so its risk-neutral win probability is about 1/3. Our snapshots agree: 1DTE 1:2 spreads put the
  call midpoint about +0.5 sigma (VIX units) above spot and the put midpoint about -0.3 sigma below.
- The market already prices the up-day bias. Real 1DTE quotes give P(next close > spot) = **55.5%**
  (mid prices, SPY and QQQ, `skew_output.txt`), against 49% from flat Black-Scholes. A plain
  Black-Scholes model at VIX therefore hands "always buy call spreads" a fake +0.08R per trade. We
  dropped that model and price off the real quote curve instead.

## Part 1: the journal's actual calls on real quotes (9 days)

`dte_spreads.py` part 1. The entry is the 15:35 ET option snapshot (`data/ibkr/options`), with
the forecast made at 15:00. We pay the ask on the long leg and take the bid on the short leg,
pay $0.65 per contract per leg, use width <= $5 (so one spread fits $5k, $100-150 at risk) and
settle at the next close. The snapshots for 11-09 and 11-16 are missing. The 11-20 snapshot is
Yahoo, with no call quotes near the money, so the journal's best call (up before the +4.7% day)
can't be priced.

| direction source | 1:1 win | 1:1 mean R | 1:2 win | 1:2 mean R | 1:2 total |
|---|---|---|---|---|---|
| journal (9 days, SPY + QQQ) | 72% | +0.39 | 61% | +0.71 | +$1,460 |
| always down (10 days) | 60% | +0.15 | 50% | +0.39 | +$736 |
| always up (9 days) | 33% | -0.34 | 22% | -0.34 | -$418 |

It looks great, but SPY and QQQ got the same call on most days, so these are about 9 independent
outcomes from a selloff (SPY -1.5% over the period, with daily moves of 1-5%). Most of the
journal's edge here is being bearish in a falling market. On all 13 scored days its 1-day hit rate
is 69%, against 65% for always-down. P(>= 9 of 13 by coin flip) = 13%.

## Part 2: what accuracy would it take, 2008-2026

The spreads are priced each day with the real 1DTE implied-probability curve from our 12
snapshots, with strikes in VIX/VXN sigmas, a width of 0.5% of spot, ~2c of bid/ask and $1.30 of
commission. A synthetic forecaster gets the close-to-close direction right with probability q,
independent of the move's size. We risk 2% of equity per trade, every trading day. Each figure is
the median of 300 forecaster draws.

**SPY** (buy-and-hold: 10.9% CAGR, Sharpe 0.62, max DD -52%):

| q (direction hit rate) | 1:1 win | 1:1 R/trade | 1:1 CAGR / Sharpe / DD | 1:2 win | 1:2 R/trade | 1:2 CAGR / Sharpe / DD |
|---|---|---|---|---|---|---|
| 50% | 50% | -0.018 | -13% / -0.34 / -95% | 32% | -0.159 | -58% / -2.10 / -100% |
| 55% | 54% | +0.060 | +30% / 1.09 / -43% | 35% | -0.075 | -36% / -0.96 / -100% |
| 60% | 58% | +0.139 | +93% / 2.52 / -27% | 38% | +0.009 | -3% / 0.11 / -95% |
| 65% | 62% | +0.217 | +186% / 4.03 / -20% | 41% | +0.093 | +47% / 1.15 / -72% |
| 69% | 65% | +0.280 | +291% / 5.32 / -17% | 44% | +0.160 | +105% / 1.98 / -58% |

QQQ (buy-and-hold: 15.4%, 0.75, -49%) is nearly identical; `output.txt` has both, plus 5% risk.

- **1:2 is worse than 1:1 at every accuracy.** Its strike sits further out, and real one-day moves
  are smaller than VIX implies (the variance risk premium), so paying for a big move is the
  overpriced bet. Always buying 1:2 call spreads lost 0.20R per trade on SPY; 1:1 lost 0.09R.
- **A 1:2 win rate above 50% would need roughly 80% direction accuracy.** Even at 69% the spread
  wins only 44% of the time.
- **Matching SPY's CAGR at 2% risk a day** takes about 53% accuracy with 1:1 and about 62% with
  1:2. The volatility drag of daily 2% bets is about 5%/yr at 1:1 and 10%/yr at 1:2.
- The spread adds no edge of its own. It is a capped, leveraged way to bet on direction. A 55%
  daily direction call (independent of size) is worth about the same Sharpe trading SPY long/short.
  This repo has tested 27 single-index timing rules and found nothing near that
  (research/fear_timing/README.md).

## Caveats

- The price curve comes from 12 days of a high-volatility month (VIX 17-36). In calm markets its
  shape in VIX sigmas may differ. The odd +0.05R for always-buying 1:1 put spreads on SPY is
  probably this calibration noise (about +-0.05R).
- The forecaster's accuracy is independent of the move's size. A forecaster who is right on the big
  days (as the journal was on 11-19 and 11-20) does better at 1:2, and one who is right only on
  small days does worse.
- Commission is charged on entry only, and expiry pays intrinsic at the close. In practice, a
  spread that finishes between its strikes has to be closed before 16:00, at one more spread plus
  commission, or it risks exercise or assignment overnight. 2DTE was not modeled; it holds through
  an extra session at a higher debit for the same strikes.
- At $5k, one $3-5-wide SPY spread risks $100-170, which is 2-3.4% of the account. Whole contracts
  make the sizing lumpy.
- The curve was calibrated when 1-day implied vol equaled VIX (VIX1D/VIX = 1.00). In calm markets
  that ratio is ~0.8 (round 2), so the strikes for a given probability sit closer to spot than
  modeled here. That likely makes the 1:2 breakeven somewhat pessimistic. The 1:1 spread
  (midpoint +0.14 sd) barely moves.

## Round 2: ATM / ITM long options with a stop (2026-11-24)

Question (owner): buy a 1:1 at-the-money or in-the-money call or put, and use a stop loss to
cut the loss when the direction is wrong. At expiry an option is all intrinsic value and its
extrinsic value goes to zero.

**Verdict:** going in the money and adding a stop both help a little, but they only move the bet
closer to just trading the shares. Shares need ~51% accuracy (at $5k costs). Holding an ITM option
to expiry needs ~50-55%, holding ATM ~49-63%, and a 0.5-sigma stop takes off about 2-4 points. The
deal-breaker is size: one SPY or QQQ contract is 6-22% of a $5k account. At that size, even a
55-60% forecaster hits 87-100% drawdowns in the simulation. If the journal really is right 55% of
the time, 1x shares long/short from 15:35 to the next close would earn ~16%/yr on SPY (~24% on
QQQ) before compounding, against ~9.5% buy-and-hold over 2021-2026.

**Extrinsic value is the cost.** You pay it at entry and it is gone by expiry whatever happens. A
1DTE ATM option carries the most of it: 0.42-0.48% of spot on SPY over 2021-2026 (about $3.00-3.50
at $720) and $4.20 in the volatile Nov-2026 snapshots. The underlying must move that far your way
just to break even at expiry. An ITM option is mostly intrinsic value, so it moves almost
one-for-one with the underlying. Deep enough, it is leveraged shares with a floor at the premium.

Method (`itm_stops.py`): entry at 15:35 ET on Massive minute paths (Nov 2021 to Nov 2026, 1,260
days each for SPY and QQQ), expiry at the next close. Option value along the path = intrinsic +
Black-Scholes extrinsic, scaled by real market / model ratios by moneyness from our snapshots
(`extrinsic_check.py`). The snapshots show ITM calls carry 1.1-1.4x the model's extrinsic and ITM
puts 0.4-0.8x (skew). Half-spreads also come from the snapshots ($0.01 ATM, up to $0.08 for ITM
puts), plus $0.65 per contract each way. Gaps fill at the open. The forecaster model is the same
synthetic one as part 2.

Pricing is the big unknown. CBOE's 1-day VIX (VIX1D) averaged 0.82x VIX since 2023 (0.78x with
VIX under 15) but sat at 1.00x during the snapshot month, so raw VIX overprices 1-day options in
calm markets. We ran both: "1d" scales VIX/VXN by the VIX1D/VIX ratio at that VIX level; "raw"
doesn't. The gap between them, about 0.1R per trade, is as big as most effects measured here.
Under the 1d scaling some no-skill (q = 50%) QQQ variants show +0.11R, which can't be real. So
trust the comparisons, not the absolute levels.

Breakeven accuracy q (1d / raw pricing):

| | SPY hold | SPY stop 0.5 sd | QQQ hold | QQQ stop 0.5 sd |
|---|---|---|---|---|
| shares 1x ($5k costs) | 50.9% | | 50.7% | |
| ATM | 54.2% / 63.4% | 52.1% / 61.0% | 48.8% / 57.1% | 45.2% / 53.3% |
| ITM 0.5 sd | 53.2% / 57.7% | 50.6% / 54.3% | 49.7% / 54.3% | 46.4% / 49.9% |
| ITM 1 sd | 52.5% / 54.7% | 50.7% / 51.9% | 50.4% / 52.7% | 48.1% / 49.2% |

- **ITM beats ATM when options are rich** (raw pricing: 54.7% vs 63.4% on SPY). At fair prices
  they are about even. ITM never came out much worse.
- **A stop 0.5 daily sigma against you** lowers the breakeven by 2-4 points everywhere. It also
  stops out 19-21% of the trades that were right (14-15% under raw pricing): they reverse and
  finish your way. In this model its gain comes from holding less time, which means paying less
  of the extrinsic. That only works if the option stays richly priced when you sell it. A
  1-sigma stop rarely triggers (3-4%) and changes little. No stop helps overnight: entry is at
  15:35, and a gap through the stop fills at the open.
- **A stop at -50% of premium** (`prem50`) on ATM options stops out 42-47% of right calls.
- **One contract per day on $5k** (`one_contract.py`): ATM is $305-390 (6-8% of the account)
  and ITM 1 sd is $860-1,100 (17-22%), for about $60k of SPY exposure. In every variant at
  q = 55-60%, the median max drawdown is 87-100%. The simulation's 5%-of-equity sizing is not
  possible with ITM SPY/QQQ contracts at $5k.
- **Exactly one contract a day, no resizing** (`one_contract_fixed.py`, owner's follow-up: "we
  just buy 1 contract a day, we don't use the full 5k"): P&L adds up instead of compounding, at
  today's contract size. One contract swings $250-700 a day, so a year of daily bets has a
  standard deviation of about $4-11k, more than the account. The table shows the share of 1,000
  forecaster draws in which the $5k reaches $0 within the 5 years:

| SPY, chance the $5k hits $0 (1d / raw pricing) | q = 55% | q = 60% |
|---|---|---|
| ATM, hold | 47% / 100% | 8% / 71% |
| ATM, stop 0.5 sd | 19% / 93% | 3% / 25% |
| ITM 1 sd, hold | 54% / 69% | 18% / 24% |
| ITM 1 sd, stop 0.5 sd | 28% / 31% | 9% / 10% |

  The median worst drawdown at q = 55% is $12-18k (1d pricing). QQQ under 1d pricing makes
  money even at q = 50%, which is the pricing error noted above, so its rows aren't shown here
  (`one_contract_fixed_output.txt` has them). One contract is not a small bet at $5k. The way
  to shrink it is a narrow debit spread ($1-2 wide, $50-100 at risk, part 1) or a smaller share
  position.

## Round 3: 0DTE from the open, sold at 15:50 (2026-11-24)

Question (owner): buy an ITM 0DTE at the open and sell it at 15:50. A blow-up is acceptable,
because it's one contract inside a larger portfolio. So judge it by expected dollars and their
swing, not by ruin of the $5k.

**Verdict: no better than the 1DTE version, probably worse.** Buying at 9:35 skips the overnight
gap, and the overnight gap is where most of the drift was. Since Nov 2021, SPY made +6.5%/yr
overnight and +2.4%/yr from 9:30 to 16:00; QQQ made +9.7% and +0.8%. The 9:35-15:50 move is also
smaller: mean |move| 0.60% on SPY, against 0.80% from 15:35 to the next close. Yet the option
still prices the whole session. One ITM contract a day swings about $7-10k a year (1 sd) either
way, and its expected value at 55% accuracy runs from +$1.7k to -$7.4k a year on SPY, depending
on how 0DTE options are really priced at the open. We have no quotes to settle that.

Method (`zero_dte.py`): the same option model as round 2, entry at the 9:35 bar's open,
exit at the 15:50 bar's open with 10 minutes left. Implied vol comes from the *previous* close.
Using today's VIX close would leak the day's move into the price. The entry half-spread is
doubled for the opening minutes. There are three pricing levels: raw VIX; "1d" (the VIX1D/VIX
ratio); and "1d x intraday", which also removes the overnight share of daily variance (35% for
SPY and QQQ, 30-48% by year) since it has already happened by 9:35. The last is the most
buyer-friendly and probably too cheap: QQQ ATM with a stop makes money at q = 50% under it.

Breakeven accuracy on the 9:35-15:50 direction (intraday / 1d / raw pricing):

| | SPY | QQQ |
|---|---|---|
| shares 1x long/short ($5k costs) | 51.2% | 50.9% |
| ATM, hold | 56.7% / 69.8% / 80.8% | 50.9% / 62.7% / 72.6% |
| ITM 1 sd, hold | 54.6% / 57.7% / 59.3% | 52.6% / 55.7% / 57.6% |
| ITM 1 sd, stop 0.5 sd | 54.9% / 56.2% / 57.5% | 51.2% / 53.0% / 54.7% |
| (1DTE ITM 1 sd hold, round 2) | 52.5% / - / 54.7% | 50.4% / - / 52.7% |

- At the open, the ATM option is the worst choice. ITM is cheaper per unit of direction, but
  still needs 3-8 points more accuracy than shares.
- The journal on this window: its 1-day calls matched the target day's 9:35-15:50 direction
  71% of the time, against 67% close-to-close (12 days). Again, the sample is tiny.
- The daily option log doesn't capture same-day expiries (the 15:35 snapshot's nearest expiry
  is the next day), so 0DTE pricing at the open is modeled here, not measured. **From
  2026-11-25 the `options_0dte` job snapshots SPY/QQQ 0DTE at 09:40 and 15:50 ET**: every strike
  within +-4%, into `data/ibkr/options/0dte/<date>/<open|close>_<SYM>.parquet`. 09:40 rather
  than 9:35 keeps it clear of ORB's entry. Smoke-tested on frozen evening quotes: SPY 116/116
  and QQQ 102/102 contracts quoted in 15-18 s. After a few weeks, replace the model's pricing
  with these quotes and rerun round 3.

**Buying history instead (Massive options plan).** A one-month subscription can supply 2+
years of SPY/QQQ 0DTE prices at once, but you can't keep the raw files after cancelling.
Massive's Market Data Terms (Section 8, last updated 2026-11-03) say: "When your license to any
Information ends, you must stop using it and delete it promptly, and in any event within thirty
(30) days, including downloaded files, stored copies and caches." They also say: "You may keep
and use, for your own personal purposes, your own analyses, code and other results that do not
contain the Information and cannot reasonably be used to recreate it."
- So the allowed route is: subscribe for a month, download only SPY/QQQ contracts, run the
  study, keep the derived results, and delete the raw files within 30 days of the license
  ending. Derived results means things like a table of 0DTE implied vol vs VIX1D by regime, or
  the backtest's P&L.
- Cancelling takes effect at the end of the paid period, with no refund. Backups that aren't
  used may keep a copy for at most 90 days.
- Which options tier includes minute bars, trades or quotes in flat files could not be
  confirmed: the pricing page didn't render. Minute bars of trades would be enough for liquid
  near-the-money SPY/QQQ 0DTE contracts; bid/ask quotes are better but bulkier. Check
  massive.com/pricing before paying.

**Why Black-Scholes is off on short-dated options** (and why we calibrate to quotes): it assumes
one constant volatility and smooth random moves. Real 1-day prices differ in four ways.
- The skew: puts below spot are rich and calls above are cheap, so the market prices "up by
  tomorrow" at 55.5%, not 49%.
- Volatility isn't spread evenly over the clock: the open and close are busy, midday is quiet,
  and 8:30 / 14:00 data releases add jumps.
- The overnight gap holds about a third of the daily variance.
- 1-day implied vol drifts against VIX: 0.8x in calm markets, 1.2x in panics.
None of this is an edge in itself. You trade at the market's price, so a buyer only wins if the
underlying moves more than the implied vol said, or in the right direction more often than the
price assumes.

## Round 4: 0 vs 1 vs 2DTE, OTM/ATM/ITM, hold vs stop, against SPXL/TQQQ (2026-11-24)

*Superseded by round 5: this table used pooled SPY+QQQ calibration and pricing that let some
variants make money with no skill.*

Question (owner): compare every variant at assumed win rates of 55/60/65%, and against buying or
shorting TQQQ / SPXL instead.

**Verdict: at any win rate, a 3x ETF (or plain shares) matches or beats every SPY option
variant on risk-adjusted return.** Options only look bigger in dollars because one contract
carries $30-60k of exposure. Among options, ITM beats ATM, which beats OTM; 1DTE is about the
same as 2DTE and both are well ahead of 0DTE. A stop helps ATM/ITM a little. OTM loses money at
55% in every SPY window.

Method (`compare_all.py`, full output in `compare_all_output.txt`): the round 2/3 option
models. 2DTE is new: 15:35 to the close two sessions later, one trade every other day. OTM 0.5 sd
is also new. Shares and the 3x ETFs trade $5k long or short over the same windows, from
Massive minute bars: 3 bp round trip for the 3x ETFs (1.5 bp for SPY/QQQ), short borrow 2%/yr
per night. Split days in the unadjusted files are dropped. The forecaster is right about the
underlying's direction with probability q. Stats are exact for that mix: breakeven q,
expected $/yr, Sharpe = mean / sd of trade P&L x sqrt(trades a year). That Sharpe doesn't
depend on position size, so it is the fair cross-instrument comparison. Option cells are
ranges over the pricing assumptions.

SPY, Sharpe at a 55% / 60% / 65% win rate (options: range over pricing):

| | breakeven | 55% | 60% | 65% | $/yr at 60% | worst trade |
|---|---|---|---|---|---|---|
| 0DTE OTM 0.5 sd, hold | 60-116% | -5.7 to -0.6 | -5.0 to -0.1 | -4.4 to 0.5 | -$20k to -$0.2k | -$584 |
| 0DTE ATM, hold | 56-77% | -4.0 to -0.1 | -3.0 to 0.8 | -2.1 to 1.6 | -$18k to +$5k | -$1,045 |
| 0DTE ITM 1 sd, stop | 54-57% | -0.4 to 0.2 | 0.6 to 1.0 | 1.6 to 1.9 | +$5k to +$8k | -$1,389 |
| 1DTE OTM 0.5 sd, hold | 57-73% | -1.9 to -0.3 | -1.3 to 0.3 | -0.8 to 0.9 | -$8k to +$2k | -$575 |
| 1DTE ATM, hold | 54-61% | -1.1 to 0.2 | -0.2 to 1.1 | 0.7 to 2.0 | -$1k to +$9k | -$1,082 |
| 1DTE ITM 1 sd, hold | 52-54% | 0.2 to 0.7 | 1.4 to 1.8 | 2.6 to 3.0 | +$16k to +$20k | -$2,992 |
| 1DTE ITM 1 sd, stop | 50-51% | 0.7 to 0.9 | 1.7 to 1.8 | 2.6 to 2.7 | +$17k to +$18k | -$2,313 |
| 2DTE ATM, hold | 52-59% | -0.6 to 0.4 | 0.1 to 1.1 | 0.8 to 1.7 | +$1k to +$8k | -$1,513 |
| 2DTE ITM 1 sd, hold | 52-54% | 0.2 to 0.6 | 1.1 to 1.4 | 2.0 to 2.3 | +$12k to +$15k | -$4,200 |
| SPY 1x, $5k long/short (1-day) | 51.0% | 0.91 | 2.05 | 3.22 | +$1.8k | -$539 |
| **SPXL 3x, $5k long/short (1-day)** | **50.7%** | **0.97** | **2.12** | **3.30** | **+$5.5k** | **-$1,441** |

- SPXL/TQQQ have the same Sharpe as 1x shares: leverage scales the dollars, not the
  risk-adjusted return. They're slightly better net of costs, because the commission doesn't
  triple. Over the 9:35-15:50 and 2-day windows SPXL scores 0.91/2.02/3.16 and 0.74/1.59/2.46.
  TQQQ is 1.00-1.03 / 2.14-2.21 / 3.33-3.42 (0DTE and 1-day windows).
- One 1DTE ITM 1 sd SPY contract makes 3-4x SPXL's dollars at 60%, with lower Sharpe and
  bigger single losses: up to -$3,000, against -$1,441 for $5k of SPXL.
- **QQQ options are flattered by the model.** Several QQQ 1/2DTE variants break even below 50%
  under both pricings (e.g. 1DTE ITM 1 sd with a stop: 47.6-48.9%), i.e. they make money with
  no skill. Two likely reasons: VXN was close to QQQ's realized vol in this sample, and the
  12-day calibration prices ITM puts cheaply. Don't read QQQ option rows as an edge over TQQQ
  until the 0DTE/1DTE snapshots recalibrate them.
- Shorting a 3x ETF is not defined-risk: a gap against you has no cap, and borrow can get
  expensive or unavailable. A long option's loss is capped at its premium. Long/flat (no
  shorts) avoids that, at the cost of only acting on "up" calls.

## Round 5: fixing the free lunch, QQQ/TQQQ table (2026-11-24)

Question (owner): several variants broke even below a 50% win rate, which shouldn't be
possible. Are the assumptions bad? Also, what does 1DTE ITM with a stop make at 55%, and what
do QQQ options vs TQQQ look like?

**Yes, two assumptions were bad.** A forecaster at 50% buys calls and puts at random. That is a
long-volatility bet, and it only pays if options are priced below the volatility that follows.
Real index options almost always cost more than that (the variance risk premium).
1. **Cheap implied vol.** Over the 1DTE window (15:35 to the next close) the "1d" pricing
   charged QQQ 0.96x the volatility QQQ then delivered and SPY 1.05x; raw VXN/VIX charged 1.06x
   and 1.15x. At 0.96x a coin flip makes money.
2. **Pooled calibration.** SPY and QQQ quotes were pooled, but QQQ's 1DTE options are richer
   against VXN (ATM extrinsic 1.0-1.04x Black-Scholes, ITM calls 1.2-1.55x) than SPY's against
   VIX (0.85-0.88x ATM). Pooling made QQQ options too cheap and SPY's too dear.

Fixes in `compare_all.py`:
- Each ticker uses its own quote calibration.
- New base case "vrp15": ATM implied vol = 1.15x the window's realized vol in that calendar
  year, with the skew shape from the quotes. The year's realized vol sets only the price level,
  never a signal.
- Under vrp15 every variant needs over 50% to break even (lowest 50.4%). Raw VIX/VXN is the
  optimistic end. It still gives QQQ's stop variants a sliver of free money (breakeven
  49.4-49.6%), so part of the stop's benefit is likely the model's constant-vol, sticky-skew
  marks.
- "1d" pricing is dropped for 1-2DTE.

QQQ, base case (vrp15). One contract per trade at today's size; $5k for QQQ/TQQQ; raw-pricing
breakeven in brackets:

| | breakeven | $/yr at 55% | 60% | 65% | Sharpe 55 / 60 / 65% |
|---|---|---|---|---|---|
| 0DTE ATM, hold | 64.3% (75.1%) | -$12.4k | -$5.8k | +$0.9k | -1.70 / -0.77 / 0.12 |
| 0DTE ITM 1 sd, stop | 54.1% (55.5%) | +$1.5k | +$10.1k | +$18.6k | 0.17 / 1.13 / 2.07 |
| 1DTE OTM 0.5 sd, hold | 73.7% (65.5%) | -$14.5k | -$10.6k | -$6.7k | -2.13 / -1.51 / -0.93 |
| 1DTE ATM, hold | 62.9% (59.2%) | -$14.0k | -$5.2k | +$3.7k | -1.46 / -0.53 / 0.37 |
| 1DTE ATM, stop | 60.3% (55.7%) | -$7.3k | -$0.5k | +$6.4k | -0.85 / -0.05 / 0.70 |
| 1DTE ITM 1 sd, hold | 54.3% (53.5%) | +$2.3k | +$18.7k | +$35.1k | 0.17 / 1.36 / 2.57 |
| 1DTE ITM 1 sd, stop | 50.6% (49.6%) | +$10.7k | +$22.6k | +$34.6k | 0.92 / 1.92 / 2.91 |
| 2DTE ITM 1 sd, stop | 50.4% (49.4%) | +$6.4k | +$13.3k | +$20.2k | 0.61 / 1.24 / 1.86 |
| QQQ 1x $5k, 1-day | 50.7% | +$1.2k | +$2.6k | +$3.9k | 0.99 / 2.16 / 3.37 |
| **TQQQ 3x $5k, 1-day** | **50.5%** | **+$3.7k** | **+$7.8k** | **+$11.9k** | **1.03 / 2.21 / 3.42** |

SPY, base case (vrp15), same layout:

| | breakeven | $/yr at 55% | 60% | 65% | Sharpe 55 / 60 / 65% |
|---|---|---|---|---|---|
| 0DTE OTM 0.5 sd, hold | 75.3% (101.8%) | -$9.5k | -$7.2k | -$4.8k | -2.06 / -1.49 / -0.97 |
| 0DTE ATM, hold | 65.8% (70.1%) | -$11.6k | -$6.2k | -$0.9k | -1.87 / -0.98 / -0.13 |
| 0DTE ITM 1 sd, hold | 54.2% (56.5%) | +$1.7k | +$11.6k | +$21.5k | 0.19 / 1.33 / 2.47 |
| 0DTE ITM 1 sd, stop | 54.3% (55.0%) | +$1.0k | +$7.9k | +$14.8k | 0.13 / 1.05 / 1.94 |
| 1DTE OTM 0.5 sd, hold | 71.5% (63.3%) | -$10.2k | -$7.1k | -$4.0k | -1.75 / -1.18 / -0.64 |
| 1DTE ATM, hold | 63.9% (55.3%) | -$12.7k | -$5.6k | +$1.5k | -1.59 / -0.69 / 0.18 |
| 1DTE ATM, stop | 65.3% (52.7%) | -$11.1k | -$5.7k | -$0.3k | -1.58 / -0.79 / -0.04 |
| 1DTE ITM 1 sd, hold | 52.3% (52.3%) | +$7.1k | +$20.3k | +$33.4k | 0.63 / 1.79 / 2.97 |
| 1DTE ITM 1 sd, stop | 50.9% (50.2%) | +$7.7k | +$17.3k | +$26.8k | 0.82 / 1.80 / 2.75 |
| 2DTE ATM, hold | 61.1% (53.7%) | -$6.3k | -$1.2k | +$4.0k | -0.83 / -0.15 / 0.50 |
| 2DTE ITM 1 sd, hold | 51.9% (51.9%) | +$5.9k | +$15.3k | +$24.7k | 0.53 / 1.39 / 2.26 |
| 2DTE ITM 1 sd, stop | 50.4% (50.0%) | +$5.1k | +$10.6k | +$16.1k | 0.58 / 1.19 / 1.78 |
| SPY 1x $5k, 1-day | 51.0% | +$0.8k | +$1.8k | +$2.8k | 0.91 / 2.05 / 3.22 |
| **SPXL 3x $5k, 1-day** | **50.7%** | **+$2.6k** | **+$5.5k** | **+$8.5k** | **0.97 / 2.12 / 3.30** |

SPY options trail SPXL's Sharpe at every win rate. The stop raises Sharpe at 55% (0.82 vs 0.63)
but gives up dollars at 60% and above, because it cuts winners that dip first. Worst single
trades: 1DTE ITM about -$2.3k with a stop and -$2.9k held, against -$1.4k for $5k of SPXL.
`compare_all_output.txt` has every row.

- **Same Sharpe, bigger bet.** At 55-65%, the best option (1DTE ITM 1 sd with a stop) has
  about the same Sharpe as TQQQ (0.92 vs 1.03 at 55%). It makes ~3x the dollars because one
  contract is ~$55k of QQQ exposure for ~$960 of premium, against ~$15k for $5k of TQQQ.
  It's a bigger bet with a cap on the loss, not a better one.
- **Win rate here means direction accuracy.** Below 50% you cannot make money on a
  symmetric bet. A *trade* win rate below 50% can still pay when winners are bigger than
  losers (ORB wins ~44% of trades), but that is a different number.
- **How long it takes to know.** The standard error of a hit rate over n days is about
  0.5/sqrt(n). Telling 55% from 50% at 2 standard errors takes about 400 trading days (~1.6
  years); 60% vs 50% takes about 100. The journal's 69% over 13 days has a 2-standard-error
  band of roughly 43-95%.

## Account size for one QQQ 1DTE ~1 sd ITM contract a day (2026-11-24)

Question (owner): how much cash keeps the journal trade's option account from blowing up with
one contract a day? `account_size.py` (`account_size_output.txt`) uses the round-5 model: one
trade a day in history order, P&L added up, 2,000 random one-year windows. The median loss on a
wrong day is ~$640, and the worst single trade -$1,800 to -$2,000.

| win rate | expected / yr | worst drawdown in a year: median | 95% | 99% | over ~5 years, 95% |
|---|---|---|---|---|---|
| 50% (no edge) | -$14.1k | $21k | $42k | $52k | $129k |
| 55% | +$2.3k | $13k | $28k | $35k | $59k |
| 60% | +$18.7k | $8.9k | $18k | $24k | $29k |

Options at 1.15x realized vol (vrp15); raw VXN pricing is ~10% kinder. Add one premium
(~$1,000-1,500) for the next trade. Alpaca also auto-liquidates expiring ITM options at 15:45 ET
for broad ETFs when the account can't afford exercise (~$65k for one QQQ contract), so the trade
runs at 15:15 (research/journal_v2/protocol.md, amendment 7).

## If we test it

Run it forward and pre-register it, the same way as the journal (LLM signals are forward-only).
Each day at 15:00, the journal's mandatory 1-day SPY/QQQ call becomes a 1:1 1DTE debit spread priced
from live IBKR quotes. Score it against always-up, always-down and the mirror spread. Pass/kill
after 60 and 120 days, like the journal's other tests. Paper only, no orders before a pass.

Run: `uv run python research/short_dte_spreads/dte_spreads.py` (~20 s) and `skew_check.py`.
