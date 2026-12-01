# QQQ prior-session levels

The prospective study starts November 18, 2026. It asks whether a morning reversal across the prior low or high earns enough to cover a small account's trading costs. The mini freezes the levels before the open and scores the signals against consolidated minute bars after the session.

## Frozen rules for version 1

- Use the most recent 200 adjusted QQQ daily closes in the mini's ETF cache through the immediately preceding session. A prior close strictly below their average qualifies. Skip a known QQQ split effective on the observation date.
- Use the prior high and low from the daily ETF cache as of the planning date. The newest adjusted daily bar supplies the price levels. The exploratory analysis used extrema of regular-session minute bars, so vendor differences can affect marginal touches.
- For the long, the opening price must be at or above the level. A one-minute close strictly below it followed by a later close strictly above it triggers the first reclaim. For the short, mirror the rule around the prior high. Both signal bars must start between 09:30 and 11:59 Eastern inclusive.
- Score one independent observation per setup per session. Enter at the next minute open and exit at the open exactly 30 minutes later. Size each observation to whole shares with a $2,500 budget at the reference entry open.
- Run the same rules on two control levels. Multiply the preceding session's close by the high/close or low/close ratio from the sixth preceding session. Controls can trigger on different sessions. Report each sample individually.
- Score IBKR Tiered and a hypothetical zero-commission broker at one basis point adverse slippage per side. Also score the zero-commission broker at three basis points per side. Freeze each model's commission and regulatory fee inputs with the plan. Short borrow, financing and locate availability are outside these estimates. Overlapping observations are independent and their returns should not be combined into an account return.

## Operation

The existing mini morning job runs `python -m horizon_trader.intraday.qqq_levels run` after the Massive minute download. It freezes the current day's plan before 09:30 Eastern. A manual run after 16:10 can freeze the next session when the completed daily cache is ready. Historical plans cannot be added after the open. Previous frozen plans are scored when complete minute files arrive. Missing inputs remain retryable. The logger sends no orders.

The ops machine stores the frozen plans, timestamps, minute-open reference prices, signed shares and per-model outcomes in `data/journal/qqq_levels/v1.sqlite`. Each trade also records the latest IBKR observer quote received at or before each reference time when it is live, two-sided and at most two seconds old. A missing quote is stored as null. Quote snapshots describe displayed prices, and simulated fills use the declared slippage assumptions.

Run `.venv\Scripts\python.exe -m horizon_trader.intraday.qqq_levels status` on the mini for pending sessions, missed plans, sample counts and net results. Compare each real level with its control and account for sampling uncertainty before drawing conclusions.
