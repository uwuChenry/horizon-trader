# Forecast journal: an LLM analyst team, scored forward

**Status:** running daily since 2026-11-05. **No verdict yet** (interim look in the Log). Rules:
[protocol.md](protocol.md), written before any run.

**Question:** can an LLM team that reasons about the market the way a discretionary trader does
(selloffs, leverage and margin calls, politics, the AI-capex story, what options already
price) make better-than-chance calls and option trades? A backtest can't answer it: the model
has read what happened afterwards (see [llm_fundamentals](../llm_fundamentals/README.md)). So
every view is written down before the outcome exists and scored automatically. It never places
an order.

Design adapted from [TradingAgents](../tradingagents/README.md)
([arXiv 2412.20138](https://arxiv.org/abs/2412.20138)): separate analysts and a bull/bear
debate, but risk is enforced by code and the evidence is forward only.

## Pipeline (one run = 8 `codex exec` calls on GPT-6.1 Sol)
Every role runs on `gpt-6.1-sol` through the Codex CLI (`llm/codex.py`, the owner's ChatGPT
login, no API key). It was switched from Claude on 2026-11-05, before the first run, to save
Claude usage (protocol amendment). Claude models still work via `--model`/`--analyst-model`.

1. **Market packet** (code, `agents/market.py`): 21 ETFs (market, sectors, rates, credit,
   dollar, gold, oil, bitcoin) with 1/5/20-day returns, moving-average distance, 20-day vol
   and distance from the 52-week high; VIX and VIX3M term structure; HYG/IEF as a credit
   gauge; options-implied ~1-week moves (ATM straddle) for SPY, QQQ, IWM and SMH.
2. **Analysts** (parallel): market (packet only, no tools), news and macro (web), earnings
   (web). Each must date and source every fact; web results from earlier years are discarded.
3. **Debate:** a bull case and a bear case, then a rebuttal from each side.
4. **Trader** (JSON schema): regime, bias, thesis, invalidation, debate winner; mandatory
   SPY/QQQ calls at 1, 5 and 20 days plus up to 4 optional; 0-3 trade specs; positions to close.
5. **Code takes over** (`agents/book.py`): resolve each spec to listed contracts, check quotes
   and risk caps, open the idea and its mirror, mark everything, close at horizon or expiry,
   score.

## Running it
```bash
uv run python -m horizon_trader.agents.journal run      # weekdays ~15:00 ET (live option quotes)
uv run python -m horizon_trader.agents.journal score    # mark/close/rescore without a new decision
uv run python -m horizon_trader.agents.journal report   # scorecard in the terminal
```
Scheduled by `deploy/windows/install_tasks.ps1` (job `horizon-trader journal`, weekdays 15:00
machine time, which assumes the PC is on New York time like the other jobs). The PC must be on
and logged in to Codex (`codex login`, ChatGPT). Usage per run: 8 Sol calls, 2 of them with
web search; each role's token usage is logged in `raw/<role>.json` (Claude runs also log a
dollar cost, which the dashboard shows).

Option bid/ask: live IBKR quotes first (IB Gateway must be running and logged in at 15:00;
read-only, client id 31), Yahoo's ~15-minute-delayed quotes as the per-contract fallback.
Every priced leg stores `quote_source` (`ibkr` or `yahoo`), and implied moves say
`mid, ibkr` or `mid, yahoo`.

Outside market hours Yahoo shows 0/0 option quotes, so ideas are rejected ("no live quote")
while the reasoning and forecasts are still logged.

## Files (`data/journal/`, git-ignored)
- `days/<date>/`: `packet.md`/`.json`, `reports/<role>.md`, `raw/<role>.prompt.md` and
  `raw/<role>.json` (the full CLI output: model, tokens or cost, web searches), `decision.json` (the
  trader's answer, problems, how each idea was priced or why it was rejected).
- `forecasts.csv` (every call with `prompt_sha` and model), `scored_forecasts.csv`,
  `book.json` (positions and mirrors), `marks.csv` (each run's mark per position),
  `summary.json`.
- `data/live/journal_shadow/equity.csv` + `state.json`: the ideas' hypothetical $10k book, so
  it shows on the Live page next to the other forward tests.

Dashboard: the **Journal** page (scorecard, each day's brief, forecasts, ideas, the full
reports and debate, the book).

## Log
| Date | Notes |
|---|---|
| 2026-11-05 | Built and unit-tested with a fake market and a fake Claude; not yet run for real. Switched to GPT-6.1 Sol via Codex before the first run; a real trader-schema call and a web-search call worked. |
| 2026-11-30 | Interim look, off the protocol's schedule ([interim_edge.py](interim_edge.py), owner's question): QQQ 1-day calls, signed return s x r_QQQ (= the scorecard's `edge`), 15 scored days (11-05 to 11-25), 12 down / 3 up calls. Mean +1.23%/day, t 1.75, hit 67%; always long +0.08%, always short -0.08%, fade today's move +0.30%, follow it -0.30%. QQQ was flat over the period, so it is timing, not the bearish lean (bias part -0.05%/day). A forecaster with the same 12/3 mix placed at random beats it in 2.4% of the 455 arrangements. But it rests on two calls: down before 11-20 (-5.7%) and up before 11-23 (+7.0%); without them +0.45%/day, t 0.85. 15 days of a 3%-a-day tape, chosen for a look because the number looked good; the protocol's primary test (5-day calls) is at t -0.05 on 6 non-overlapping calls, and 1-day calls get no PASS before ~400 days. The dashboard's pooled t 2.25 counts SPY and QQQ as independent; they move together. Promising, not evidence. |
