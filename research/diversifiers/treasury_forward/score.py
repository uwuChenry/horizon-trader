"""Score the Treasury calendar forward test (research/diversifiers/treasury_forward/protocol.md).

    uv run python research/diversifiers/treasury_forward/score.py

Reads schedule_frozen.csv, prices each closed window and its placebo from IEF's adjusted closes
(dividends included), and prints per-window returns plus the checkpoint statistics. Windows
whose sell close is not in the data yet are listed as pending. Places no orders.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from horizon_trader.datasources.store import load_bars

HERE = Path(__file__).parent
COST = 0.0002  # per side, as in the backtests


def window_return(px: pd.Series, buy, sell) -> float:
    buy, sell = pd.Timestamp(buy), pd.Timestamp(sell)
    if buy not in px.index or sell not in px.index:
        return np.nan
    return px[sell] / px[buy] - 1


def stats(x: pd.Series) -> str:
    x = x.dropna()
    if len(x) < 2:
        return f"n {len(x)}"
    t = x.mean() / x.std() * np.sqrt(len(x))
    return f"n {len(x)}, mean {x.mean() * 1e4:+.1f} bps, t {t:.2f}, hit {(x > 0).mean():.0%}"


def main() -> None:
    sch = pd.read_csv(HERE / "schedule_frozen.csv")
    px = load_bars(["IEF"], refresh=True)["close"]["IEF"].dropna()
    sch["gross"] = [
        window_return(px, b, s) for b, s in zip(sch.buy_close, sch.sell_close, strict=True)
    ]
    sch["net"] = sch["gross"] - 2 * COST
    sch["placebo"] = [
        window_return(px, b, s)
        for b, s in zip(sch.placebo_buy_close, sch.placebo_sell_close, strict=True)
    ]
    show = sch.assign(**{c: (sch[c] * 1e4).round(1) for c in ("gross", "net", "placebo")})
    print(f"IEF adjusted closes through {px.index[-1].date()} (bps per window)")
    print(show.fillna({"fomc_date": ""}).to_string(index=False))
    for name, part in (("month-end", sch[sch.window == "M"]), ("FOMC", sch[sch.window == "F"]),
                       ("pooled", sch)):  # fmt: skip
        print(f"{name:>9}: net {stats(part['net'])} | placebo {stats(part['placebo'])}")


if __name__ == "__main__":
    main()
