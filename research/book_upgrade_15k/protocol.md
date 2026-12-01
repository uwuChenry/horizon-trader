# Protocol: upgrading the book in four steps ($15k, $0 commission). Written 2026-11-24, before any results

Owner's request after [book_variants_15k](../book_variants_15k/README.md): do all four
improvements.
1. Overlay the two intraday sleeves now in paper trading, ORB and QQQ noise.
2. Replace the RSI(2) swing sleeve.
3. Size the sleeves by risk instead of capital.
4. Apply modest leverage to the whole book.

The starting point is that study's best variant, **V3**: momentum 0.30, risk parity 0.25,
vol-managed QQQ 0.20, RSI(2) 0.15, 10% cash.

Common conditions: $15,000; **$0 commission** with the SEC/FINRA fees on sells kept; 5 bps
slippage on ETFs; fractional shares; the normal daily backtester (signals at the close, fills
at the next open, 2% band). Sharpe is excess of 13-week T-bills. Steps are cumulative and each
is judged against the step before it.

## Daily-book steps (2008-01-01 to the latest close; halves 2008-2016 / 2017-2026)
- **S0** V3 as is.
- **S2: drop RSI(2).** Its role was diversification, which moves to the intraday overlays of
  step 1. Its 15% goes to the other three sleeves in proportion (0.36 / 0.30 / 0.24, total
  0.90). Adopted if the Sharpe is not lower than S0's over 2008-2026. This step can't raise the
  Sharpe by design; it only has to do no harm.
- **S3: size by risk.** At each month-end close, each sleeve's allocation is proportional to
  1 / its trailing 252-day volatility. Volatility is measured on the sleeve's own daily
  returns: its target weights from the previous close times the assets' returns. Allocations
  are scaled to total 0.90, and S2's fixed allocations apply until a year of history exists.
  The combined targets then pass the usual per-name cap (0.6) and gross limit (1.0). Passes if
  the Sharpe beats S2's overall and in both halves.
- **S4: 1.5x leverage on S3.** Daily return = 1.5 x S3's return minus margin interest on
  max(0, 1.5 x gross - 1) of equity. The rate is IBKR Pro's on balances under $100k: benchmark
  (13-week T-bill as the proxy) + 1.5%. This assumes daily rebalancing to 1.5x, which is
  slightly optimistic. Passes if CAGR beats S3's in both halves with a max drawdown of 20% or
  less. Sharpe isn't expected to rise; leverage only scales it, less the interest.

## Intraday overlays (2021-11-15 to 2026-11-20, the cached ORB and QQQ minute data; halves 2021-11..2023 / 2024..2026)
- **ORB**: the Stocks-in-Play baseline (`orb_ideas` baseline: top-1, 1 ATR stop, stop-limit
  entry, measured stop-out slippage, hold to the close), $0 plan, leverage capped at 1.0x.
- **QQQ noise**: noise-area momentum (`market_momentum`), 2% daily vol target, $0 plan,
  0.5c/share slippage, leverage capped at **1.5x**, down from its 4x default.
- Both size off the full account and are flat at the close. Daily returns add to the book's,
  as in `backtest/mix.py`'s overlay. The caps keep the worst case within IBKR's 4x intraday
  limit: 1.5 (levered book) + 1.0 + 1.5 = 4.0.
- **Overlay test:** S4 + ORB + QQQ noise against S4 alone (and S3 + both against S3). Passes
  if the Sharpe is higher over the full overlay period and in both halves. ORB and QQQ noise
  alone are also reported.

## Caveats known in advance
- ORB and QQQ noise were developed on this same 2021-2026 data. QQQ was picked after SPY's
  noise test failed, so the overlay result is in-sample whatever it shows. Paper trading is
  the real test.
- The book's history is 18 years, but the overlays have only 5. A margin account and the
  account's intraday margin / PDT status must allow this before any of it could be traded.
