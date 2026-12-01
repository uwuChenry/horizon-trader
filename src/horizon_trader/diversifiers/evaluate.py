"""Score a candidate return stream by what it adds to the existing book (research/diversifiers/).

The rules (protocol.md, written before any candidate was run):
  D1 edge            net excess Sharpe > 0 in both halves of the candidate's own sample
  D2 diversifies     corr with the book <= 0.3 on daily AND weekly returns, and its beta to the
                     book on the book's worst 10% of days is <= 0.3 (amended 2026-11-24 after the
                     ETF benchmark: one-sided, a negative correlation is not penalized; it was
                     |corr| for the ETF benchmark, where it changed no verdict)
  D3 adds            book + candidate at a fixed risk budget (candidate scaled to half the
                     book's volatility, scale estimated on the first half only) has a higher
                     excess Sharpe than the book alone in both halves of the overlap
  PASS = D1 and D2 and D3. A full-sample t-stat >= 2 makes it a candidate; 1 <= t < 2 is
  'inconclusive' even when it passes, since most samples here are short; t < 1 is dead.
  Amendment 2 (2026-11-24, for candidates run after fomc_bonds): D1 is financing-aware. Pass
  `exposure` (long exposure held each day) to charge T-bill + 1.5% only on deployed capital, or
  `dollar_neutral=True` to charge nothing for collateral. Without either, D1 charges the T-bill
  rate every day, as the earlier studies were scored.
  Amendment 3 (2026-11-24, the full re-score, research/diversifiers/rescore/): D3 and the stack
  check add the candidate NET of the same financing (an overlay borrows while it holds), where
  before they added its raw return for free. `overlay_financing=False` reproduces the old D3.
Reported, not tested: correlations with ORB / QQQ noise / winners / SPY / TLT / GLD, the same
budget added to the full 2021+ stack (book + ORB + QQQ noise), and the in-sample best weight.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

BUDGET = 0.5  # candidate vol as a share of the book's vol when added (fixed, not optimized)
MAX_CORR = 0.3
MAX_TAIL_BETA = 0.3
TAIL_Q = 0.10
REFERENCES = ("book", "book_live", "orb", "qqq_noise", "winners", "SPY", "QQQ", "TLT", "GLD")


MARGIN_SPREAD = 0.015


def financing(index, rf: pd.Series, exposure=None, dollar_neutral: bool = False) -> pd.Series:
    """Daily financing hurdle subtracted from returns: T-bill every day (default), T-bill +
    1.5% on deployed long exposure (amendment 2), or nothing for dollar-neutral books."""
    f = rf.reindex(index).ffill().fillna(0.0)
    if dollar_neutral:
        return f * 0.0
    if exposure is not None:
        x = pd.Series(exposure).reindex(index).fillna(0.0).abs()
        return x * (f + MARGIN_SPREAD / 252)
    return f


def stats(r: pd.Series, rf: pd.Series, exposure=None, dollar_neutral: bool = False) -> dict:
    """CAGR, excess Sharpe, t-stat of the mean excess return, vol, max drawdown."""
    r = r.dropna()
    if len(r) < 20:
        return {"n": len(r)}
    ex = r - financing(r.index, rf, exposure, dollar_neutral)
    eq = (1 + r).cumprod()
    years = len(r) / 252
    sd = ex.std()
    sharpe = ex.mean() / sd * math.sqrt(252) if sd > 0 else float("nan")
    return {
        "n": len(r),
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Sharpe": sharpe,
        "t": sharpe * math.sqrt(years),
        "vol": r.std() * math.sqrt(252),
        "max_DD": (eq / eq.cummax() - 1).min(),
    }


def halves(index: pd.DatetimeIndex) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    mid = index[len(index) // 2]
    return index[index < mid], index[index >= mid]


def weekly(r: pd.Series) -> pd.Series:
    return (1 + r.fillna(0.0)).resample("W-FRI").prod() - 1


def tail_beta(cand: pd.Series, base: pd.Series, q: float = TAIL_Q) -> float:
    """Beta of the candidate to the base on the base's worst q of days."""
    df = pd.concat([cand, base], axis=1, keys=["c", "b"]).dropna()
    bad = df[df["b"] <= df["b"].quantile(q)]
    if len(bad) < 10 or bad["b"].var() == 0:
        return float("nan")
    return float(np.cov(bad["c"], bad["b"])[0, 1] / bad["b"].var())


def scale_to(cand: pd.Series, base: pd.Series, budget: float = BUDGET) -> float:
    """k so that k * cand has `budget` x base's volatility (estimated on the dates given)."""
    df = pd.concat([cand, base], axis=1, keys=["c", "b"]).dropna()
    return budget * df["b"].std() / df["c"].std()


def best_weight(cand: pd.Series, base: pd.Series, rf: pd.Series) -> float:
    """In-sample max-Sharpe k for base + k * cand (reported only; it uses the future)."""
    df = pd.concat([cand, base], axis=1, keys=["c", "b"]).dropna()
    f = rf.reindex(df.index).ffill().fillna(0.0)
    ks = np.linspace(0, 3, 301) * scale_to(df["c"], df["b"], 1.0)
    sh = [((df["b"] + k * df["c"] - f).mean() / (df["b"] + k * df["c"] - f).std()) for k in ks]
    return float(ks[int(np.nanargmax(sh))])


@dataclass
class Verdict:
    table: pd.DataFrame  # one row per period: standalone and combined stats
    corr: pd.Series  # daily correlations with each reference stream
    checks: dict  # D1/D2/D3 and the numbers behind them

    @property
    def passed(self) -> bool:
        return bool(self.checks["D1"] and self.checks["D2"] and self.checks["D3"])

    @property
    def status(self) -> str:
        t = self.checks["t"]
        if not self.passed or not t >= 1:
            return "dead"
        return "candidate" if t >= 2 else "inconclusive"


def evaluate(
    cand: pd.Series,
    streams: pd.DataFrame,
    name: str = "candidate",
    exposure: pd.Series | None = None,
    dollar_neutral: bool = False,
    overlay_financing: bool = True,
) -> Verdict:
    """Apply D1-D3 to `cand` (daily net returns on NYSE days, NaN before it exists). `exposure`
    / `dollar_neutral` select the amendment-2 financing for D1 and, unless
    `overlay_financing=False`, the amendment-3 financing for D3 (see the module docstring)."""
    rf = streams["rf"]
    cand = cand.dropna()
    cand = cand[cand.index.isin(streams.index)]
    book = streams["book"].reindex(cand.index)
    charged = overlay_financing and (exposure is not None or dollar_neutral)
    net = cand - financing(cand.index, rf, exposure, dollar_neutral) if charged else cand
    rows = []

    h1, h2 = halves(cand.index)
    fin = {"exposure": exposure, "dollar_neutral": dollar_neutral}
    full = stats(cand, rf, **fin)
    s1, s2 = stats(cand.loc[h1], rf, **fin), stats(cand.loc[h2], rf, **fin)
    d1 = s1.get("Sharpe", -1) > 0 and s2.get("Sharpe", -1) > 0
    for label, idx in (("full", cand.index), ("half 1", h1), ("half 2", h2)):
        rows.append({"series": name, "period": label, **stats(cand.loc[idx], rf, **fin)})

    # D2: correlation and tail beta against the book, daily and weekly
    both = pd.concat([cand, book], axis=1, keys=["c", "b"]).dropna()
    corr_d = both["c"].corr(both["b"])
    corr_w = weekly(both["c"]).corr(weekly(both["b"]))
    tb = tail_beta(both["c"], both["b"])
    d2 = corr_d <= MAX_CORR and corr_w <= MAX_CORR and tb <= MAX_TAIL_BETA

    # D3: book + k * cand (net of its financing under amendment 3), k fixed on the first half
    o1, o2 = halves(both.index)
    k = scale_to(both.loc[o1, "c"], both.loc[o1, "b"])
    combo = both["b"] + k * net.reindex(both.index)
    d3_rows = {}
    for label, idx in (("full", both.index), ("half 1", o1), ("half 2", o2)):
        b, c = stats(both.loc[idx, "b"], rf), stats(combo.loc[idx], rf)
        d3_rows[label] = (b["Sharpe"], c["Sharpe"])
        rows.append({"series": "book", "period": f"overlap {label}", **b})
        rows.append({"series": f"book + {k:.2f} x {name}", "period": f"overlap {label}", **c})
    d3 = all(c > b for b, c in (d3_rows["half 1"], d3_rows["half 2"]))

    # Reported: the full 2021+ stack (book + ORB + QQQ noise, same-account overlays)
    stack = (streams["book"] + streams["orb"] + streams["qqq_noise"]).dropna()
    sb = pd.concat([net, stack], axis=1, keys=["c", "s"]).dropna()
    stack_info = {}
    if len(sb) > 250:
        ks = scale_to(sb["c"], sb["s"])
        st0, st1 = stats(sb["s"], rf), stats(sb["s"] + ks * sb["c"], rf)
        rows.append({"series": "stack (book+ORB+noise)", "period": "2021+", **st0})
        rows.append({"series": f"stack + {ks:.2f} x {name}", "period": "2021+", **st1})
        stack_info = {
            "stack_corr": sb["c"].corr(sb["s"]),
            "stack_sharpe": st0["Sharpe"],
            "stack_plus_sharpe": st1["Sharpe"],
        }

    corr = pd.Series(
        {r: cand.corr(streams[r].reindex(cand.index)) for r in REFERENCES if r in streams}
    )
    checks = {
        "D1": d1,
        "D2": d2,
        "D3": d3,
        "t": full.get("t", float("nan")),
        "sharpe": full.get("Sharpe", float("nan")),
        "sharpe_h1": s1.get("Sharpe"),
        "sharpe_h2": s2.get("Sharpe"),
        "corr_book_daily": corr_d,
        "corr_book_weekly": corr_w,
        "tail_beta_book": tb,
        "k": k,
        "book_sharpe_h1_h2": (d3_rows["half 1"][0], d3_rows["half 2"][0]),
        "combo_sharpe_h1_h2": (d3_rows["half 1"][1], d3_rows["half 2"][1]),
        "best_k_in_sample": best_weight(net.reindex(both.index), both["b"], rf),
        **stack_info,
    }
    return Verdict(pd.DataFrame(rows), corr, checks)


def report(v: Verdict, name: str = "candidate") -> str:
    fmt = v.table.copy()
    for c in ("CAGR", "vol", "max_DD"):
        if c in fmt:
            fmt[c] = fmt[c].map(lambda x: f"{x:.1%}" if pd.notna(x) else "")
    for c in ("Sharpe", "t"):
        if c in fmt:
            fmt[c] = fmt[c].map(lambda x: f"{x:.2f}" if pd.notna(x) else "")
    ch = v.checks
    lines = [
        f"=== {name} ===",
        fmt.to_string(index=False),
        "correlations (daily): " + ", ".join(f"{k} {x:+.2f}" for k, x in v.corr.items()),
        f"D1 edge both halves: {ch['D1']} (Sharpe {ch['sharpe_h1']:.2f} / {ch['sharpe_h2']:.2f})",
        f"D2 diversifies: {ch['D2']} (book corr daily {ch['corr_book_daily']:+.2f}, weekly "
        f"{ch['corr_book_weekly']:+.2f}, tail beta {ch['tail_beta_book']:+.2f})",
        f"D3 adds at half the book's vol: {ch['D3']} (book {ch['book_sharpe_h1_h2'][0]:.2f}/"
        f"{ch['book_sharpe_h1_h2'][1]:.2f} -> {ch['combo_sharpe_h1_h2'][0]:.2f}/"
        f"{ch['combo_sharpe_h1_h2'][1]:.2f})",
        f"full-sample t {ch['t']:.2f}; in-sample best k {ch['best_k_in_sample']:.2f} vs fixed "
        f"{ch['k']:.2f} -> {v.status.upper()}",
    ]
    return "\n".join(lines)
