# Journal v2: two frontier models vote on tomorrow, traded on Alpaca paper

**Status: running from 2026-11-25 (forward test, pre-registered in `protocol.md`).** No results
yet. v1 (research/forecast_journal) keeps running unchanged as the baseline.

Why v2 (owner, 2026-11-24): v1's 1-day calls were 69% right over 13 days, but in a falling market
where always-down was right 65% of the time, and almost every call was confidence 1. v1 never saw
today's intraday path, tonight's earnings or tomorrow's scheduled events, and its 1-day call was a
by-product of a 1/5/20-day debate. research/short_dte_spreads showed what an edge would be worth:
TQQQ long/short breaks even at ~50.5% direction accuracy, and the best option (1DTE ~1 sd ITM)
needs ~50.5-51% under realistic pricing, with about the same Sharpe as TQQQ.

What changes:
- **Inputs about tomorrow, computed by code** (`agents/tomorrow.py`): today's gap, move since the
  open, VWAP and range position; the next session's calendar flags (holiday ahead, turn of month,
  FOMC, opex, early close); historical next-day base rates under today's conditions with n and
  the since-2015 subsample.
- **The news analyst also writes the closing-bell story** of the last 3 sessions, adding only
  what the packet lacks: yields, breadth, sentiment, the biggest movers and why. Until 2026-11-25
  a separate recap analyst wrote it (`reports/recap.md`); amendment 11 merged it into news.
- **Analysts told to cover tonight and tomorrow first** (after-close earnings, tomorrow's data).
- **Two independent forecasters** (gpt-6.2-astra at xhigh and Claude Opus 5.5 at max effort,
  each with its own web search to check the research), each writing a bull and a bear case, then a
  probability (scored with the Brier score) and a direction. **The vote calls only when both
  agree**; otherwise no trade.
- **Honest baselines in the scorecard:** always-up, always-down, same-as-today, v1, constant 54%.

The trade (`agents/journal_trader.py`, two Alpaca paper accounts): TQQQ $5k long/short in one,
one QQQ next-day option ~1 sd in the money in the other ($30k ledger), on the vote's QQQ call,
with daily call/put/TQQQ controls.

Commands:

    uv run python -m horizon_trader.agents.journal_v2 run|score|report
    uv run python -m horizon_trader.agents.journal_trader run [--exit-only]|status

Setup (done 2026-11-25): two Alpaca paper accounts ($5k TQQQ, $30k options) and their keys in `.env`:
`ALPACA_JOURNAL_TQQQ_API_KEY` / `ALPACA_JOURNAL_TQQQ_SECRET_KEY`, and
`ALPACA_JOURNAL_OPTIONS_API_KEY` / `ALPACA_JOURNAL_OPTIONS_SECRET_KEY` (options level 2+). Until
both exist, journal v2 runs and is scored, and the trade job skips itself.
