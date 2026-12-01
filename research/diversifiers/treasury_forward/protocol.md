# Protocol: Treasury calendar forward test (frozen 2026-11-24, before the first window)

**Question.** Do the two candidate Treasury windows keep earning after the backtests?
- **Month-end (M):** [month_end_treasuries](../month_end_treasuries/README.md), +15 bps/month in
  2019-26.
- **FOMC (F):** [fomc_bonds](../fomc_bonds/README.md), +21 bps/window in 2020-26.

The forward test records them on data that didn't exist when the rules were fixed. Nothing is
tuned, and nothing below changes after the first window opens.

## Windows

- **Instrument:** IEF.
- **Return:** close to close from the buy close to the sell close, using adjusted closes
  (dividends included) from the repo's bar store.
- **M:** each month's last 2 NYSE sessions. Buy at the close of the session before them; sell
  at the month's last close.
- **F:** sessions t-1, t, t+1 around each scheduled FOMC policy decision t. Buy at the close of
  t-2; sell at the close of t+1.
  - Dates come from the Fed's calendar.
  - Unscheduled meetings are excluded.
  - Meetings with no policy decision are excluded. In the Fed's 2027 calendar, revised
    2026-11-12, that is October 26-27.
- **If the Fed moves a meeting:** the window follows the date published at least 3 sessions
  before its buy close. A later change leaves the window as frozen, because that is what a
  trader would have held.
- **Overlaps:** where M and F overlap (Jan, Apr and Jul 2027, one shared session each), each
  window is scored on its own. The shared session counts in both.
- **The frozen list:** [schedule_frozen.csv](schedule_frozen.csv) (written by
  `freeze_schedule.py`) lists every window from the first buy, 2026-11-25, through 2027-11-30:
  13 M and 8 F. Later windows follow the same rule.

## Placebos (controls, scored the same way)

- **M:** the same 2 sessions, 10 sessions earlier, as in the backtest.
- **F:** the same t-1..t+1 window around the session 14 calendar days after the decision, as
  in the backtest.

## Costs

- **Net return per window:** gross minus 2 bps per side, the backtests' assumption.
- **Real IBKR Tiered cost:** about 50 shares at $5k comes to about 0.8 bps per side, and a
  market-on-close order fills at the official close.

## Judging

The per-window volatility is about 55 bps (M) and 85 bps (F). So 12 months (about 20 windows)
gives t of about 1 even if the effect is fully intact. The first checkpoint can therefore only
kill a component.

1. **Checkpoint 1, after the last window and placebo through 2027-11-30 have closed
   (2027-12-02):**
   - **KILL** a component (M or F) if its mean net window return is at or below its mean
     placebo return.
   - Otherwise it **keeps running**. No pass is claimed.
2. **Checkpoint 2, after the 2028-11-30 window (24 months):**
   - **PASS** for the sleeve if:
     - the pooled mean net window return (all M and F windows) is above zero with t >= 1.5;
     - and it is above the pooled placebo mean;
     - and neither component meets the kill rule over the 24 months.
   - Otherwise **KILL**.

## What this test does not measure

- **Fills.** Returns come from official closes. IBKR paper MOC orders would test order
  acceptance and timing; paper fills are simulated.
- **Real slippage.** Only small live trades measure it, and they need the owner's explicit
  go-ahead.
- **Live money.** Whether to put money on before checkpoint 2 is the owner's call. This
  protocol only sets the evidence label.

Scorer: `uv run python research/diversifiers/treasury_forward/score.py`.
