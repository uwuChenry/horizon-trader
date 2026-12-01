# Scoring audit: every study re-scored under one cash and financing convention (2026-11-24)

**Verdict: three real errors, all in the diversifier rules, are fixed. A repo-wide habit about
idle cash flips two other verdicts and reframes a few benchmark comparisons. Nothing that was
dead comes back.**

**Verdict changes:**
- **Dropping RSI(2) from the book** ([book_upgrade_15k](../book_upgrade_15k/README.md)) now
  fails its pre-registered rule: Sharpe 0.767 without RSI(2) vs 0.781 with it.
- **Winners momentum vs SPY levered to the same beta** ([winners_momentum](../winners_momentum/README.md))
  went from "trails" to "ties SPY, beats levered SPY". It's within noise.
- **The FOMC bond window** ([diversifiers](../diversifiers/rescore/README.md)) now passes
  every rule. The re-score's cap would keep it at "inconclusive"; the owner promoted it to
  candidate.

**Benchmark reframing:**
- **QQQ noise** now beats QQQ after publication (1.02 vs 0.94). It used to trail (1.08).
- **Every 2021-26 buy-and-hold benchmark** was overstated by about 0.15-0.25 Sharpe.

**Practical finding:** the book sits about 33-37% in cash, and IBKR pays nothing on cash at this
account size. That idle cash cost about 0.5% a year over 2008-26 and about 1.4% a year at
today's 4.1% T-bill rate.

Code:
- `uv run python -m horizon_trader.backtest.rescore_books`: the book studies.
- `uv run python -m horizon_trader.backtest.rescore_benchmarks`: winners and the intraday
  benchmarks.
- `uv run python -m horizon_trader.diversifiers.rescore [--cash-aware-book]`: the diversifiers.

The convention itself is in `backtest/excess.py` (tested in `tests/test_excess.py`). Evidence is
in the CSVs beside this file. Each re-scored study gets a note at the top of its README.

## What was wrong

**1. Diversifier scoring errors (D1-D3).** Fixed by amendments 1-3 in
[../diversifiers/protocol.md](../diversifiers/protocol.md), with the rules for the re-score
written before running:
- D2 was two-sided.
- D1 charged T-bills on days a sleeve held only cash.
- D3 added the candidate to the book with no financing, so the overlay's borrowing was free.

**2. The cash convention, repo-wide.** The simulators (PaperBroker, `diversifiers.sim`) pay no
interest on idle cash. Studies then scored in one of two ways, each biased:
- **Sharpe at a 0% rate** (`backtest.metrics`, `analytics`, most intraday and stock studies).
  This flatters anything fully invested, including the SPY/QQQ benchmarks.
- **Sharpe net of T-bills on the whole account, with idle cash still earning nothing**
  (book_variants_15k, book_upgrade_15k, the diversifier book stream). This charges interest on
  cash that never earned any, so a variant looks better just for holding less cash.

**The fair basis for comparison** credits idle cash at T-bills and charges margin on borrowing,
with x = long exposure held from the previous close:

    excess = r - x * T-bill - max(x - 1, 0) * 1.5% / 252

- **An intraday strategy** (flat overnight, x = 0) keeps its raw return.
- **Buy and hold** (x = 1) gets r - T-bill.
- **A book that is 65% invested** pays T-bills on 65% of itself.

**Reaching these numbers in real life needs the idle cash parked in T-bills.** IBKR Pro pays
nothing on the first $10k of cash and a reduced rate below $100k NAV ([IBKR interest
rates](https://www.interactivebrokers.com/en/accounts/fees/pricing-interest-rates.php)). The
old "idle cash earns nothing" runs are an honest picture of an account that leaves the cash
idle.

## Verdict changes

| Study | Before | After the re-score | Why |
|---|---|---|---|
| [book_upgrade_15k](../book_upgrade_15k/README.md) S2 "drop RSI(2)" | pass (0.728 >= 0.718) | **fail** (0.767 < 0.781) | RSI(2) is in cash 87% of the time; the old scoring charged that cash T-bills it never earned |
| [winners_momentum](../winners_momentum/README.md) top 10 vs levered SPY | trails (1.14 vs 1.22, rf = 0, free leverage) | **ties SPY, beats levered SPY** (0.72 vs 0.72 and 0.68, today's data) | levered SPY now pays margin; rf = 0 flattered the low-vol benchmark |
| [risk_parity](../risk_parity/README.md), standalone vs trend | 0.74 vs 0.73 | **trend ahead** (0.58 vs 0.54) | risk parity is always invested, trend holds ~30% cash; in the book, risk parity still wins |
| [diversifiers/fomc_bonds](../diversifiers/fomc_bonds/README.md) | fails D1 | **passes D1-D3** (t 2.35); capped at inconclusive, promoted to candidate by the owner | D1 no longer charges idle days |
| [diversifiers/st_reversal](../diversifiers/st_reversal/README.md) R2 | dead | inconclusive by the rules (t 1.2) against the old book; dead against the cash-aware book; **stays dead** | its next-tier check is still negative in 2024-26 |

## What held (re-run, same verdict)

**Book studies** (2008-26, all three Sharpes in [books_core.csv](books_core.csv),
[books_variants.csv](books_variants.csv), [books_upgrade.csv](books_upgrade.csv)):

| Run | Sharpe at 0% | Net of T-bills, idle cash at 0 (old) | Cash-aware | Mean exposure |
|---|---|---|---|---|
| SPY | 0.62 | 0.55 | 0.55 | 1.00 |
| Book, settings.yaml, $5k Tiered | 0.77 | 0.60 | 0.66 | 0.63 |
| V0 book, $15k/$0 | 0.82 | 0.64 | 0.71 | 0.63 |
| V3 (risk parity + vol-managed QQQ) | 0.90 | 0.72 | **0.78** | 0.67 |
| S2 = V3 without RSI(2) | 0.89 | 0.73 | 0.77 | 0.78 |
| S4 = 1.5x leverage on risk-sized S3 | 0.88 | 0.76 | 0.77 | 1.19 |
| RSI(2) sleeve alone | 0.46 | 0.21 | 0.42 | 0.13 |

- **book_variants_15k:** V1, V2 and V3 still beat V0 in both halves. V3's gain is +0.074
  instead of +0.078.
- **book_upgrade_15k:** risk sizing still fails, 1.5x leverage still passes (CAGR up in both
  halves, -19.8% max DD), and S4 + ORB + QQQ noise is 1.70 vs 1.69.

**Intraday studies** (ORB, QQQ noise, EMA/VWAP, ETF ORB, IFVG, inverted ORB): flat overnight,
so their reported Sharpes are already cash-aware. Only their buy-and-hold benchmarks were
flattered ([benchmarks_intraday.csv](benchmarks_intraday.csv)):

| Window | SPY at 0% -> excess | QQQ at 0% -> excess |
|---|---|---|
| ORB study, 2021-10 to 2026-05 | 0.86 -> 0.65 | 0.82 -> 0.66 |
| Noise study, before publication | 0.59 -> 0.40 | 0.50 -> 0.35 |
| Noise study, after publication (2024-05-15+) | 1.15 -> 0.89 | 1.13 -> **0.94** |

These are recomputed from adjusted closes, so the "at 0%" column differs a little from the
studies' own benchmark rows. The excess-minus-zero gap is what matters.
- **QQQ noise** at $5k Tiered made Sharpe 1.02 after publication, so it now beats QQQ held
  over the same months.
- **ORB** with measured stop-market fills (0.42) still trails SPY (0.65). Stop-limit fills
  (0.52-0.78) are about level with it.
- **ETF ORB and EMA/VWAP** lose money or compare intraday against intraday, so no verdict
  changes.

**Already scored correctly, not re-run:**
- **The fear-timing rounds** (fear_timing, momentum, lookback60, rebounds): cash earns T-bills
  and Sharpe is net of them.
- **qqq_research_cycle and shared_account:** `research_stats` credits cash income.
- **The PWB audit:** net of T-bills; that was its point.
- **gold_dollar:** compares against a random long/flat control with the same time in the
  market, so the bias cancels.
- **The diversifier combined table:** its IEF legs already paid margin. The BTC leg didn't, and
  now does.

**Unaffected by construction:**
- **Fully invested vs fully invested comparisons** (megacap, multifactor, alphas, pairs).
  multifactor's low-vol composite would only look worse.
- **CAGR with margin interest** (leverage).
- **Event studies against benchmarks** (congress, serenity, brick_alerts).
- **Forward tests** (llm_fundamentals, forecast_journal, qqq_levels).

## Practical finding: the book's idle cash

The book holds 33-37% cash on average:
- the 10% reserve for the LLM sleeve,
- RSI(2)'s mostly idle 15%,
- trend in cash on down-trending assets,
- vol-managed scaling below 1x.

In the backtest that cash earns nothing, which is also true at IBKR for this account size. In a
T-bill ETF it would have added about 0.5% a year over 2008-26:
- V0: 6.4% -> 7.0% CAGR.
- V3: 7.0% -> 7.5% CAGR.
- Sharpe: about +0.06.

At today's 4.1% T-bill yield the gap is about 1.4% a year. A monthly sweep of the idle part into
a T-bill ETF (or T-bills bought at IBKR) is close to a free improvement. Implementation details:
- **Costs:** commissions on the sweep trades, and about 0.1% a year in fund fees.
- **Withholding:** check how distributions are withheld for a non-US holder.
- **Code:** it needs a change to the live book, so it's the owner's call.

## Caveats

- **The book re-score had no protocol of its own written beforehand.** It re-applies each
  study's own pre-registered pass rule to the cash-aware returns, with no other free choice.
  The diversifier re-score had its rules written first.
- **The winners numbers come from today's data window**, 2022-12 to 2026-11 (Massive's rolling
  5 years). The strategy is weaker than in its README: rf = 0 Sharpe 0.83, -52% max drawdown,
  against 1.14 and -40% to Sep 2026. That is new data, not the scoring.
- **Every Sharpe difference here is small next to its standard error** (about 0.33 over 9
  years, about 0.5 over 4). The audit corrects biases; it doesn't make marginal results
  significant.
