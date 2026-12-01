# Journal v2 and the journal trade: pre-registered protocol

Written 2026-11-24, before the first run (2026-11-25 14:30 ET). Changing a rule below after
results exist starts a new test; record the date and reason under "Amendments".

## What is tested
1. **Forecasts (primary).** Every weekday except 13:00 early closes, two models forecast SPY and
   QQQ at 1, 5 and 20 trading days, close today to close then: gpt-6.2-astra (xhigh reasoning
   effort) and Claude Opus 5.5 (max), independently, from the same inputs. Each gives a probability
   the close is higher (p_up, 1-99) and a direction. **The vote** is a direction only where both
   agree, else "none" (abstain); its p_up is their mean. The primary test is the vote's **1-day**
   calls on SPY and QQQ.
2. **Trades (mechanics and cost honesty).** On Alpaca paper, the vote's QQQ 1-day call trades:
   TQQQ long or short ($5k ledger equity, held close to close, flat on "none"), and one QQQ
   option on the next expiry about 1 standard deviation in the money, bought at ~15:15 and sold
   at the next run (~15:15 the next session). This checks order handling, real fills and the
   option cost model of research/short_dte_spreads, not the edge (which is the forecast test).

## Inputs (identical for both forecasters)
- v1's market packet (agents/market.py): 21 ETFs over 1/5/20 days, MAs, realized vol, VIX term
  structure, credit, 7-day implied moves.
- Tomorrow facts, computed by code (agents/tomorrow.py), nothing after the run time: today's path
  so far (gap, move since the open, range position, VWAP; Yahoo 1-minute bars); the next session's
  calendar (weekday, holiday ahead, turn of month, FOMC, monthly opex, early close, likely jobs
  report); next-session base rates for SPY and QQQ under today's conditions (today's move bucket,
  VIX bucket, the calendar flags) with n and the since-2015 subsample.
- Three analyst reports, written once by gpt-6.2-sol at high effort (amendment 10): news and
  earnings (live web search; both cover tonight and tomorrow first; news also writes the last 3
  sessions' closing-bell story, adding only what the packet lacks: yields, breadth, sentiment,
  the biggest movers and why) and market (no tools).

## Baselines (on exactly the forecasts scored)
- Always-up and always-down hit rates; "same direction as today's move"; v1's call on the same
  day and ticker; a constant p_up of 54% for the Brier score.
- Each model alone (scored separately); the vote's coverage (share of days it calls).

## Decision rules
SPY and QQQ move together (same call on most days), so the effective sample is about one call a
day. Telling 55% from 50% at 2 standard errors takes ~400 calls.
- **KILL at 120 run days:** the vote's 1-day hit rate is at or below the better of always-up and
  always-down on the same calls, **or** its Brier score is no better than the constant 54%.
- **Candidate at 250 run days:** hit rate at least 3 points above the better baseline, and the
  mean signed next-day return of the called side > 0 with t > 1.5 (one call per day: QQQ).
- **PASS at 400 vote calls:** the same with t > 2. Only a PASS justifies discussing real money
  (small, defined risk, the owner's explicit go-ahead).
- Model comparisons (Astra vs Claude vs the vote vs v1) are reported, never decision rules.
- **Trades:** run while the forecast test runs; stopped with it. Reported: P&L per ledger, the
  controls below, and option fills vs the mid and vs the cost model's half-spread.

## Fixed setup
- Schedule (New York time): journal v2 14:30 (`ops.jobs journal_v2`), trade 15:15
  (`journal_trade`). The trade uses the vote only if `vote.json` exists by then; otherwise it is
  flat that day. On 13:00 early closes v2 doesn't run and the 12:15 `early_exit` job only exits
  (amendment 9).
- Models: analysts `gpt-6.2-sol` (high) via `codex exec`; forecasters `gpt-6.2-astra` (xhigh) and
  `claude-opus-5-5` (max, `claude -p --effort max`), both with live web search to check the
  research and the latest news. Claude Fable 5.2 was the first choice but
  needs paid usage credits on this plan. Each call is capped at 25 minutes. **Any prompt edit
  (`prompts_v2.prompt_sha`) or model change is a new test segment.**
- Records: everything under `data/journal/v2/days/<date>/` before any outcome exists; a day is
  never rebuilt; `forecasts.csv` has one row per model and the vote.
- Trade rules (agents/journal_trader.py): two Alpaca paper accounts, each with its own virtual
  ledger ($5k TQQQ, $30k option, amendment 8):
  `ALPACA_JOURNAL_TQQQ_*` -> `journal_tqqq_alpaca`, `ALPACA_JOURNAL_OPTIONS_*` (options level 2+)
  -> `journal_qqq1dte_alpaca`; each account reconciles with its own ledger.
  - TQQQ: target = floor(ledger equity / price) shares in the vote's direction; shorts only when
    Alpaca marks TQQQ shortable and easy to borrow; a flip closes first, then opens; market
    orders resent up to 3 times.
  - Option: next QQQ expiry (must be the next session), strike nearest spot x (1 -/+ sd) with sd =
    ATM straddle / (0.798 x spot) from live quotes (IBKR NBBO first, Alpaca indicative fallback);
    skipped if quoted wider than 15% of mid or dearer than the ledger's cash; limit at the mid
    stepped to the ask in 4 steps of 15 s; unfilled = no option that day. Exits: the same steps
    to the bid, then a market order, so nothing is held into expiry.
  - Controls: every run day (traded or not) records the mid of that day's call and put candidate
    and TQQQ, and the next run records their mids again: always-up (call), always-down (put),
    the vote's side, and TQQQ's return, all at mid.
  - Kill switch (`data/live/KILL`) or a 13:00 close: exits only.

## Known limits (accepted up front)
- Paper fills are simulated by Alpaca: realistic order handling, not realistic slippage.
- When IB Gateway is down or blocked (error 10197), option quotes are Alpaca's free indicative
  feed (approximate).
- Yahoo intraday bars and yfinance closes are prototype sources; the base rates use adjusted
  daily closes since 1993 (SPY) / 1999 (QQQ) and are deliberately simple.
- Web research isn't reproducible and neither CLI can set temperature; reruns would differ.
- The vote needs both models: a failed or late call means no trade that day (it is recorded).
- Max effort is slow and uses the owner's ChatGPT and Claude quotas; a quota or login failure
  shows up as a missing day (health check "Journal v2").

## Amendments
- 2026-11-25 ~00:40 ET, before the first run (no v2 day existed): (1) a fourth analyst, the
  **recap** (web search, gpt-6.2-astra max): the previous session's closing bell and today so
  far, in the style of the trading-desk summaries the owner reads on Discord; (2) the **Claude
  forecaster gets live web search** to check the research (the Astra forecaster stays without
  tools); (3) the trade uses **two Alpaca paper accounts**, TQQQ and options, so buying power,
  margin and positions never mix. `prompt_sha` changed with (1) and (2); the first run is the
  first segment. (4) An analyst call that fails is recorded in `vote.json` and the forecasters
  get the other reports (with a note that one is missing) instead of the day being lost. A test
  run the same night (scratch folder, not data/journal) hit the ChatGPT plan's usage limit
  during the three parallel max-effort web analysts; the limit message is now in the error.
  (5) So the **analysts run at high effort** (v1's level, which has run daily within the plan);
  the two forecasters keep max. Otherwise v2 at 14:30 could use up the quota and make v1 miss
  its 15:00 run, and v1's missed days are lost for good. The Claude forecaster in that test
  run (web search, max) took 9.3 minutes and 63 turns.
- 2026-11-24 ~20:15 ET, before the first run: (6) the **Astra forecaster gets web search too**
  (owner). The full test run that evening (scratch folder, analysts high, forecasters max) took
  11 minutes; its forecasters disagreed on the 1-day calls because only Claude, with web search,
  saw the evening's futures and Asian chip selloff. Web + structured output on Codex is the same
  call shape as the contest trader's daily research call.
- 2026-11-24 ~20:25 ET, before the first trade: (7) the **trade moves from 15:42 to 15:15**.
  Alpaca auto-liquidates expiring ITM options at 15:45 ET (broad ETFs; 15:30 stocks) in accounts
  without the buying power to exercise (~$65k for one QQQ contract) and may cancel a working
  close order; 15:42 was too close. The test run's v2 finished in 11 minutes from 14:30.
- 2026-11-25 ~00:45 ET, before the first trade: (8) the **option ledger starts at $30k, not
  $5k** (owner funded the options paper account with $30k; the TQQQ account and ledger stay at
  $5k). One ~1 sd ITM contract a day can lose ~$640 on a typical wrong day and up to ~$2k; at 55%
  accuracy the 95th-percentile one-year drawdown was ~$28k (research/short_dte_spreads, account
  size), so a $5k ledger would likely run out of premium within months. Still one contract per
  run; the ledger's size changes no trade until it would have run dry. The paper account can't
  afford exercise (~$65k), so a failed 15:15 sell is auto-liquidated by Alpaca at 15:45, not
  exercised into QQQ shares.
- 2026-11-25 ~01:00 ET, before the first trade: (9) on 13:00 early closes the **exits run at
  12:15** (new `early_exit` job), not 12:40 inside `early_close`. Alpaca doesn't publish its
  half-day auto-liquidation time (normally 15:45 ET for QQQ options, opening-order cutoff 15:30);
  if it moves with the close it would be ~12:45, five minutes after the old exit. 12:15 keeps
  the normal day's 45 minutes before the close. The first such exit is 2026-11-27 (today's
  option expires then). The 0DTE close snapshot and option chains stay at 12:40.
- 2026-11-25 ~16:30 ET, after the first run (owner): (10) **analysts on `gpt-6.2-sol` (high)
  instead of `gpt-6.2-astra` (high); the Astra forecaster at xhigh instead of max**; Claude
  unchanged (max, its own quota). Why: v2's first run (14:30-14:42) used up the ChatGPT plan, and
  v1 failed at 15:00 with the usage limit (rerun at 15:24 after the owner reset usage; finished
  15:30, so v1 lost no day). Token counts from the day's raw files, priced at API rates as a proxy
  (OpenAI doesn't publish how the plan weighs models or cached tokens): recap $2.45, news $2.01,
  earnings $2.06, market $0.14, Astra forecaster at max $1.16, i.e. ~$7.8 against ~$1.1 for the
  contest trader and ~$1.2 for v1. Each web analyst read 2.1-2.7M input tokens (95% cached) as
  search results piled up over many turns; the max-effort forecaster read 463k and wrote 12k. Sol
  costs a quarter of Astra per token; Artificial Analysis (Intelligence Index v5.0.2, checked
  2026-11-25) scores Astra xhigh equal to max (62; high 60) at $2.52 vs $4.00 per task and 8.1 vs
  14.7 minutes, and GPT-6.2 Sol's family headline at 57. Expected v2 usage: ~$2.4. Both models
  were checked under the owner's Codex login with one tiny call each. (11) Same day (owner): the
  **recap analyst is merged into news** and `recap.md` is no longer written. Today's two reports
  repeated the same data releases, holiday calendar and policy news, and most of the recap's
  index, VIX, gold, oil and bitcoin numbers were already in the code packet. The news prompt now
  covers the last 3 sessions in closing-bell style but adds only what the packet lacks (10y/2y
  yields, breadth and volume, Fear & Greed, put/call, the biggest movers and why; earnings movers
  in one line since the earnings analyst covers them), with a 900-word cap (earnings keeps 700;
  the cap moved from the shared web rules into each prompt). One web analyst fewer saves ~$0.6 a day on Sol, so
  expected v2 usage is ~$1.8. `prompt_sha` e1fa554dedc2 -> 6dc7e5c97f26. Model and prompt changes,
  so **2026-11-25 is segment 1 (one day) and segment 2 starts with the next run (2026-11-30)**;
  `forecasts.csv` carries `prompt_sha` and `vote.json` each day's analyst and forecaster settings.
  The decision clock (120/250 run days, 400 calls) counts segment 2; segment 1 stays in the record
  and is reported separately.
