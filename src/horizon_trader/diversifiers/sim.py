"""Small long/short weight backtester for the diversifier studies.

Targets (fractions of equity, may be negative) are decided at the close of a signal date and
traded at the NEXT session's open; between trades the weights drift with prices. Costs: a
per-asset slippage rate on traded notional, SEC fee on sells, and a yearly borrow rate on short
notional. Returns are daily, net.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from horizon_trader.execution import costs


def _drift(h: np.ndarray, r: np.ndarray, g: float) -> np.ndarray:
    return h * (1 + r) / (1 + g) if 1 + g > 0 else h * 0.0


def run_weights(
    targets: pd.DataFrame,
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    slippage: float | pd.Series = 0.0005,
    borrow: float = 0.01,
    sell_fee: float = costs.SEC_FEE,
    with_exposure: bool = False,
) -> tuple[pd.Series, ...]:
    """targets: rows = signal dates (decided at that close), columns = assets. Returns (daily net
    returns, daily traded notional as a fraction of equity), from the first trade on, and with
    `with_exposure` also the long notional held overnight into each day (for financing)."""
    cols = list(targets.columns)
    idx = closes.index
    c = closes[cols].to_numpy()
    o = opens[cols].reindex(idx).to_numpy()
    slip = (
        slippage.reindex(cols).fillna(0.0005).to_numpy()
        if isinstance(slippage, pd.Series)
        else np.full(len(cols), float(slippage))
    )
    trade_on: dict[int, np.ndarray] = {}
    for d, row in targets.iterrows():
        pos = int(idx.searchsorted(d, side="right"))
        if pos < len(idx):
            trade_on[pos] = row.fillna(0.0).to_numpy()
    h = np.zeros(len(cols))
    out, turn, longx = np.zeros(len(idx)), np.zeros(len(idx)), np.zeros(len(idx))
    for i in range(1, len(idx)):
        longx[i] = np.clip(h, 0, None).sum()
        fin = np.clip(-h, 0, None).sum() * borrow / 252
        g1, cost = 0.0, 0.0
        if i in trade_on:
            rn = np.nan_to_num(o[i] / c[i - 1] - 1)
            g1 = float(h @ rn)
            h = _drift(h, rn, g1)
            new = trade_on[i]
            dh = np.abs(new - h)
            cost = float(dh @ slip + np.clip(h - new, 0, None).sum() * sell_fee)
            turn[i] = dh.sum()
            h = new.copy()
            r = np.nan_to_num(c[i] / o[i] - 1)
        else:
            r = np.nan_to_num(c[i] / c[i - 1] - 1)
        g2 = float(h @ r)
        out[i] = (1 + g1) * (1 - cost) * (1 + g2) - 1 - fin
        h = _drift(h, r, g2)
    first = min(trade_on) if trade_on else len(idx) - 1
    res = pd.Series(out[first:], index=idx[first:]), pd.Series(turn[first:], index=idx[first:])
    return (*res, pd.Series(longx[first:], index=idx[first:])) if with_exposure else res


def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period("M")).max().to_numpy())
