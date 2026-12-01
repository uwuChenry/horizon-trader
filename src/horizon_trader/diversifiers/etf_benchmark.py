"""Off-the-shelf diversifier ETFs, bought and held, scored against the book.

    uv run python -m horizon_trader.diversifiers.etf_benchmark

Pre-registered list and rules: research/diversifiers/etf_benchmark/protocol.md.
"""

from __future__ import annotations

import pandas as pd

from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import streams as S

FUNDS = {
    "DBMF": "managed futures (SG CTA replication)",
    "KMLM": "managed futures (Mount Lucas trend)",
    "WTMF": "managed futures (WisdomTree)",
    "CTA": "managed futures (Simplify)",
    "BTAL": "anti-beta long/short",
    "MNA": "merger arbitrage",
    "QAI": "hedge-fund replication",
    "TAIL": "tail-risk hedge",
    "PUTW": "S&P put-writing",
    "RPAR": "risk parity",
    "UUP": "long US dollar",
}


def main() -> None:
    streams = S.load()
    closes = load_bars(list(FUNDS))["close"]
    rows = []
    for t, label in FUNDS.items():
        if t not in closes or closes[t].dropna().empty:
            print(f"{t}: no data")
            continue
        r = closes[t].pct_change().dropna()
        r.iloc[0] -= 0.0005  # buy once at 5 bps
        v = E.evaluate(r, streams, t)
        print(E.report(v, f"{t} ({label})"), "\n")
        c = v.checks
        rows.append(
            {
                "fund": t,
                "category": label,
                "from": r.index[0].date(),
                "Sharpe": c["sharpe"],
                "t": c["t"],
                "Sharpe h1": c["sharpe_h1"],
                "Sharpe h2": c["sharpe_h2"],
                "corr book d": c["corr_book_daily"],
                "corr book w": c["corr_book_weekly"],
                "tail beta": c["tail_beta_book"],
                "corr SPY": v.corr.get("SPY"),
                "book Sh h1/h2": "{:.2f}/{:.2f}".format(*c["book_sharpe_h1_h2"]),
                "+fund Sh h1/h2": "{:.2f}/{:.2f}".format(*c["combo_sharpe_h1_h2"]),
                "stack corr": c.get("stack_corr"),
                "stack Sh": c.get("stack_sharpe"),
                "stack+ Sh": c.get("stack_plus_sharpe"),
                "D1": c["D1"],
                "D2": c["D2"],
                "D3": c["D3"],
                "verdict": v.status,
            }
        )
    table = pd.DataFrame(rows).set_index("fund")
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(table.round(2).to_string())
    out = S.cache_dir() / "etf_benchmark.csv"
    table.to_csv(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
