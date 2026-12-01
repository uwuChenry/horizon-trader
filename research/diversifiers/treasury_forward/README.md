# Treasury calendar forward test: month-end and FOMC windows in IEF (from 2026-11-25)

**Status: running. No windows have closed yet.** The rules and every window through 2027-11-30
were frozen on 2026-11-24, before the first buy at the close on 2026-11-25. The test has
three parts:
- [protocol.md](protocol.md): the rules.
- [schedule_frozen.csv](schedule_frozen.csv): 13 month-end and 8 FOMC windows, each with a
  placebo window.
- `score.py`: prices each window from IEF's official closes after it closes.

Scoring needs no scheduled job, because the windows are fixed by the calendar. It places no
orders.

**What would decide it:**
- **Checkpoint 1 (2027-12-02):** a component is killed if its mean window return is at or
  below its placebo. A year of data can catch a broken edge but can't prove a working one
  (expected t is about 1).
- **Checkpoint 2 (after 2028-11-30):** pass requires a pooled t >= 1.5 above zero and above the
  placebo.

**What it doesn't cover:**
- **Order mechanics:** IBKR paper market-on-close orders would test them.
- **Real fills:** only small live trades measure them.

Both are the owner's call.

Run: `uv run python research/diversifiers/treasury_forward/score.py`.

**On the dashboard:** the Live page shows the ledger `treasury_calendar_shadow`:
- **What it holds:** $5k, 1x IEF in the same frozen windows.
- **Fills:** at the close, paying the IBKR Tiered commission.
- **Updates:** rebuilt from scratch each evening by the 18:00 job
  (`diversifiers.treasury_forward update`).

The ledger shows the money path. This README's table and `score.py` carry the
window-vs-placebo statistics that decide the test.

## Results so far

| Windows closed | Month-end mean (placebo) | FOMC mean (placebo) | Pooled t |
|---|---|---|---|
| 0 of 21 | n/a | n/a | n/a |
