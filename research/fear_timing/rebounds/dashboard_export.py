"""Export the two passing timing rules (and buy & hold) as JSON files for the results page.

    uv run python research/fear_timing/rebounds/dashboard_export.py <out_dir>

Writes curves.json (weekly growth of $1, drawdown, exposure), summary.json (per market and
rule) and episodes.json (Nasdaq-100 bear markets: fall avoided, rebound captured), each as
{rows, meta}, with this script and the strategy module embedded in meta.
"""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

import pandas as pd

from horizon_trader.macro import rebound as rb

RULES = {"B0 buy & hold": "Buy & hold", "B2 12-month in/out": "12-month trend",
         "B3 vol-managed": "Vol-managed"}  # fmt: skip
MARKETS = ["Nasdaq-100", "QQQ", "SPY", "S&P 500"]


def main(out: Path) -> None:
    data = rb.load_all()
    curves, summary, episodes = [], [], {}
    for market in MARKETS:
        df = data[market]
        w = rb.weights(df["close"])
        start = max(s.first_valid_index() for s in w.values())
        d = df.loc[start:]
        for key, label in RULES.items():
            r = rb.returns(w[key].loc[d.index], d)
            eq = (1 + r["ret"]).cumprod()
            frame = pd.DataFrame(
                {"growth": eq, "drawdown": eq / eq.cummax() - 1, "exposure": r["held"]}
            )
            weekly = frame.resample("W-FRI").last().dropna()
            weekly.index = [i.date() for i in frame["growth"].resample("W-FRI").apply(
                lambda s: s.index[-1] if len(s) else pd.NaT).dropna()]  # fmt: skip
            for day, row in weekly.iterrows():
                curves.append({"date": str(day), "market": market, "rule": label,
                               "growth": round(float(row.growth), 5),
                               "drawdown": round(float(row.drawdown), 4),
                               "exposure": round(float(row.exposure), 3)})  # fmt: skip
            s = rb.stats(r)
            halves = [rb.stats(r.loc[a:b])["Sharpe"] for a, b in rb.NDX_HALVES]
            summary.append({
                "market": market, "rule": label,
                "from": str(r.index[0].date()), "to": str(r.index[-1].date()),
                "cagr_pct": round(s["CAGR"] * 100, 1), "sharpe": round(s["Sharpe"], 2),
                "sharpe_1986_2005": round(halves[0], 2) if market == "Nasdaq-100" else None,
                "sharpe_2006_2026": round(halves[1], 2) if market == "Nasdaq-100" else None,
                "max_drawdown_pct": round(s["MaxDD"] * 100),
                "avg_exposure_pct": round(s["exposure"] * 100),
                "exposure_now_pct": round(float(w[key].dropna().iloc[-1]) * 100),
            })  # fmt: skip
            if market == "Nasdaq-100" and key != "B0 buy & hold":
                episodes[label] = rb.capture(r, df["close"], rb.MARKETS[market][2])

    trend, vol = episodes["12-month trend"], episodes["Vol-managed"]
    ep_rows = []
    for (_, t), (_, v) in zip(trend.iterrows(), vol.iterrows(), strict=True):
        ep_rows.append({"peak": str(t.peak), "trough": str(t.trough), "recovered": str(t.recovered),
                        "index_fall_pct": round(t.index_fall * 100),
                        "trend_fall_avoided_pct": round(t.fall_avoided * 100),
                        "trend_rebound_captured_pct": round(t.rebound_captured * 100),
                        "vol_fall_avoided_pct": round(v.fall_avoided * 100),
                        "vol_rebound_captured_pct": round(v.rebound_captured * 100)})  # fmt: skip
    ep_rows.append({"peak": "Median", "trough": "", "recovered": "",
                    "index_fall_pct": round(trend.index_fall.median() * 100),
                    "trend_fall_avoided_pct": round(trend.fall_avoided.median() * 100),
                    "trend_rebound_captured_pct": round(trend.rebound_captured.median() * 100),
                    "vol_fall_avoided_pct": round(vol.fall_avoided.median() * 100),
                    "vol_rebound_captured_pct":
                        round(vol.rebound_captured.median() * 100)})  # fmt: skip

    meta = [
        {"label": "dashboard_export.py", "value": Path(__file__).read_text(encoding="utf-8"),
         "type": "code", "lang": "python"},
        {"label": "rebound.py (rules, returns, stats)", "value": inspect.getsource(rb),
         "type": "code", "lang": "python"},
        {"label": "Input", "value": "yfinance daily closes ^NDX, QQQ, SPY, ^GSPC; ^IRX T-bills"},
        {"label": "Rules fixed before testing",
         "value": "research/fear_timing/rebounds/protocol.md"},
    ]  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("curves", curves), ("summary", summary), ("episodes", ep_rows)):
        payload = json.dumps({"rows": rows, "meta": meta}, allow_nan=False, separators=(",", ":"))
        (out / f"{name}.json").write_bytes(payload.encode("utf-8"))
        print(name, len(rows), "rows", round(len(payload) / 1e6, 2), "MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
