"""Treasury calendar forward test as a Live-page ledger (research/diversifiers/treasury_forward/).

    uv run python -m horizon_trader.diversifiers.treasury_forward update   # evening job, ops only

Rebuilds data/live/treasury_calendar_shadow/ from the frozen windows (schedule_frozen.csv) and
IEF's closes:
- A virtual $5k holds 1x equity in IEF in the union of the month-end and FOMC windows.
- It buys at the close before each holding period and sells at its last close. A market-on-close
  order fills at the official close, so there is no slippage term.
- Each fill pays the IBKR Tiered commission. Idle cash earns nothing, as in the other ledgers.
- Prices are dividend-adjusted closes, so a dividend inside a window counts, and old fill prices
  sit a little below the printed closes.

The ledger is rebuilt from scratch on every run, so a rerun or a revised bar can't fork it. It
places no orders. The protocol's statistics (each window vs its placebo) come from
research/diversifiers/treasury_forward/score.py.
"""

from __future__ import annotations

import argparse
import math

import numpy as np
import pandas as pd

from horizon_trader.config import REPO_ROOT, require_ops
from horizon_trader.execution.costs import CostModel, ibkr_costs
from horizon_trader.execution.ledger import FILL_COLUMNS, Ledger, write_marks

LEDGER = "treasury_calendar_shadow"
ETF = "IEF"
STARTING_CASH = 5_000.0
START = pd.Timestamp("2026-11-24")  # the session before the first buy (2026-11-25)
SCHEDULE = REPO_ROOT / "research" / "diversifiers" / "treasury_forward" / "schedule_frozen.csv"


def load_schedule() -> pd.DataFrame:
    return pd.read_csv(SCHEDULE, parse_dates=["buy_close", "sell_close"])


def in_position(index: pd.DatetimeIndex, schedule: pd.DataFrame) -> pd.Series:
    """True at close d when IEF is held into the next session: buy_close <= d < sell_close for
    some window. Overlapping or touching windows merge into one holding period."""
    on = np.zeros(len(index), dtype=bool)
    for w in schedule.itertuples():
        on |= (index >= w.buy_close) & (index < w.sell_close)
    return pd.Series(on, index=index)


def build(
    closes: pd.Series, schedule: pd.DataFrame, costs: CostModel, cash: float = STARTING_CASH
) -> tuple[pd.DataFrame, pd.DataFrame, float, float]:
    """(equity rows, fills, cash, shares) for the closes from START on."""
    closes = closes.loc[START:].dropna()
    on = in_position(closes.index, schedule)
    shares, rows, fills = 0.0, [], []
    for d, px in closes.items():
        want = bool(on[d])
        if want and shares == 0:
            qty = cash / px
            qty = (cash - costs.total(qty, px)) / px
            fee = costs.total(qty, px)
            cash -= qty * px + fee
            shares = qty
            fills.append((d, qty, px, fee, "buy"))
        elif not want and shares > 0:
            fee = costs.total(-shares, px)
            cash += shares * px - fee
            fills.append((d, -shares, px, fee, "sell"))
            shares = 0.0
        rows.append({"date": d.strftime("%Y-%m-%d"), "equity": cash + shares * px, "cash": cash})
    fills_df = pd.DataFrame(
        [{"time": f"{d:%Y-%m-%d} 16:00:00", "strategy": LEDGER, "source": "close", "symbol": ETF,
          "quantity": q, "price": p, "ref_price": p, "open_price": math.nan, "commission": fee,
          "modeled_commission": fee, "exec_id": f"{LEDGER}-{d:%Y-%m-%d}-{side}"}
         for d, q, p, fee, side in fills],
        columns=FILL_COLUMNS,
    )  # fmt: skip
    return pd.DataFrame(rows, columns=["date", "equity", "cash"]), fills_df, cash, shares


def write(closes: pd.Series, schedule: pd.DataFrame, root=None) -> pd.DataFrame:
    """Write equity.csv, fills.csv, state.json and marks.json; returns the equity rows."""
    eq, fills, cash, shares = build(closes, schedule, ibkr_costs("tiered", 0.0))
    folder = Ledger.directory(LEDGER, root)
    folder.mkdir(parents=True, exist_ok=True)
    for name, df in (("equity.csv", eq), ("fills.csv", fills)):
        tmp = folder / f"{name}.tmp"
        df.to_csv(tmp, index=False, lineterminator="\n")
        tmp.replace(folder / name)
    holdings = {ETF: shares} if shares > 0 else {}
    Ledger(name=LEDGER, cash=cash, holdings=holdings, root=root).save()
    if len(eq):
        write_marks(folder, eq["date"].iloc[-1], {ETF: float(closes.loc[START:].iloc[-1])}
                    if holdings else {})  # fmt: skip
    return eq


def summary(eq: pd.DataFrame, schedule: pd.DataFrame) -> str:
    if eq.empty:
        return "no sessions yet"
    last = pd.Timestamp(eq["date"].iloc[-1])
    closed = schedule[schedule["sell_close"] <= last]
    nxt = schedule[schedule["buy_close"] > last].head(1)
    when = (f"next buy at the close {nxt['buy_close'].iloc[0]:%Y-%m-%d} ({nxt['window'].iloc[0]})"
            if len(nxt) else "no frozen windows left")  # fmt: skip
    return (f"{LEDGER}: equity ${eq['equity'].iloc[-1]:,.2f} on {last:%Y-%m-%d}, "
            f"{len(closed)} of {len(schedule)} frozen windows closed; {when}")  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("action", choices=("update",))
    p.parse_args()
    require_ops("write the Treasury calendar forward-test ledger")
    from horizon_trader.datasources.store import load_bars

    closes = load_bars([ETF], refresh=True)["close"][ETF]
    schedule = load_schedule()
    eq = write(closes, schedule)
    print(summary(eq, schedule))


if __name__ == "__main__":
    main()
