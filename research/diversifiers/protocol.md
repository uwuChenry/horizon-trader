# Protocol: diversifiers for the combined book (written 2026-11-24, before any candidate ran)

**Goal.** Find strategies whose returns have little correlation with what we already run, so
the combined Sharpe goes up. A strategy is judged by what it adds to the book, not by its own
Sharpe. The question for each one is whether it adds anything, not whether it beats SPY.

**Reference streams** (`diversifiers/streams.py`, cached in `data/research/diversifiers/`),
all at $15k with $0 commission (SEC/FINRA fees and slippage kept), the setup of
[book_upgrade_15k](../book_upgrade_15k/README.md):
- `book`: V3 minus RSI(2) (risk parity + 12-1 ETF momentum + vol-managed QQQ), unlevered, 2008+.
- `orb`, `qqq_noise`: the two intraday overlays, 2021-11-15+.
- `winners`: large-cap 12-1 momentum top 10, 2022-10+.
- SPY, QQQ, TLT, GLD buy-and-hold; `rf` = 13-week T-bill.

Baseline correlations measured when the streams were built: book vs SPY 0.80, vs QQQ 0.84, vs
winners 0.72, vs ORB 0.04, vs QQQ noise -0.06. The book is mostly equity beta, so a candidate
has to be uncorrelated with equities to help.

## Pass rules (`diversifiers/evaluate.py`)

- **D1 edge:** net excess Sharpe > 0 in both halves of the candidate's own sample.
- **D2 diversifies:** |correlation| with the book <= 0.3 on daily and weekly returns, and beta
  to the book on the book's worst 10% of days <= 0.3. Weekly returns are included because
  assets that close at other times, like crypto, understate daily correlation.
- **D3 adds:** the book plus the candidate, scaled to half the book's volatility (the scale is
  estimated on the first half of the overlap only, then frozen), has a higher excess Sharpe
  than the book alone in both halves of the overlap.
- **PASS = D1 and D2 and D3.** A pass with full-sample t >= 2 is a **candidate**. A pass with
  1 <= t < 2 is **inconclusive**, since most samples here are short. Anything else is **dead**.

**Reported, not tested:** correlations with each reference stream; the same budget added to
the full 2021+ stack (book + ORB + QQQ noise); the in-sample best weight, which looks ahead and
is shown only to compare with the fixed weight.

## Rules for every sub-study

1. Each sub-study writes its own `protocol.md` before running: the rule, the source paper and
   its default parameters, the universe, the costs, and the list of variants. Nothing is tuned
   to results. A variant added after seeing results is labelled post hoc and can't pass.
2. Costs are $15k at $0 commission (SEC $20.60/$1M sold, FINRA TAF) plus slippage: 5 bps per
   side for liquid ETFs, more where measured or obvious. Strategies with many orders also get
   a $5k IBKR Tiered row, because the $0.35 minimum decides those.
3. Signals use data up to the close of day t; trades fill at the open of t+1, or at the close
   of t+1 when the rule says so. No lookahead. Any new reusable signal gets a truncation test.
4. Every variant run is logged in the sub-study's README. The umbrella README keeps the count,
   so the multiple-testing load stays visible.
5. Bad results are reported plainly.

## Amendment 1 (2026-11-24, after the ETF benchmark, before any other candidate)

D2 was written as |correlation| <= 0.3, which penalizes a *negative* correlation. A negative
correlation is the best case for diversification. It became visible when UUP failed D2 only
because its weekly correlation was -0.32. From now on D2 is one-sided: correlation <= 0.3 daily
and weekly, tail beta <= 0.3. The ETF benchmark keeps its original verdicts. The change alters
none of them: UUP's t of 0.60 makes it dead under either version. The code also now marks a
pass with t < 1 as dead, which the rules above already said.

## Amendment 2 (2026-11-24, after fomc_bonds; applies to candidates run from now on)

D1 subtracted the T-bill rate from a candidate's return on **every** day, while its idle
cash earned nothing (the repo's convention). For a fully invested sleeve that is harmless. For
a sleeve invested 10-30% of the time (calendar windows, vol-targeted crypto) it charges T-bill
interest on capital the sleeve never used. An overlay on the book's account doesn't tie up
that capital; it borrows only while it holds. D3, the overlay test, was never affected.

From now on, **D1 is financing-aware**:
- **Long or partially invested sleeves:** excess return = return - (long exposure held that
  day) x (T-bill + 1.5% margin spread).
- **Dollar-neutral books:** no financing charge, since short proceeds roughly fund the longs
  under Reg T and borrow fees are already charged.

**Past verdicts stand as registered.** A post hoc re-scoring of the affected studies is
reported in the umbrella README. A verdict it would change becomes at most "inconclusive",
never "candidate", because the rule change was prompted by seeing results.

## Amendment 3 (2026-11-24, the full re-score; applies to every study from now on)

Amendment 2 said D3 "was never affected". That was half true. D3 did not charge idle-day
T-bills, but it added the candidate's raw return to the book with no financing at all, as if
borrowing for the overlay were free. That flatters long sleeves that hold most of the time
(funds, crypto). This was found while preparing the re-score, not from a result.

From now on, **D3 and the reported 2021+ stack check add the candidate net of the same
financing as D1**: long exposure x (T-bill + 1.5%), and nothing for dollar-neutral books.

The owner asked for every study to be re-scored under amendments 1-3. The rules for that are in
[rescore/protocol.md](rescore/protocol.md) and the results in [rescore/README.md](rescore/README.md).
