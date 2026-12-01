"""Sell-side analyst rating changes and price targets, from Yahoo Finance (via yfinance).

    uv run python -m horizon_trader.analysts.archive [--refresh]

Source: Yahoo's upgradeDowngradeHistory (yfinance `Ticker.upgrades_downgrades`), one row per
analyst action: firm, from/to grade, action (up / down / init / main / reit), the price-target
action and the new and prior targets.
  - Timestamps are UTC epochs (yfinance: `pd.to_datetime(unit="s")`); converted to New York
    time here. They are Yahoo's publication times, which can trail the bank's own release to
    clients.
  - Targets are in the share units of the day they were issued, NOT split-adjusted: NVDA's
    were ~$1,100-1,400 in May 2024 and ~$140 after its 10:1 split in June. A target of 0 means
    none was given.

Universe: every company (CIK) ever in the point-in-time top 200 by market cap (Massive
month-end market caps from 2021-11-30), fetched under its latest symbol (BNY for Bank of New
York Mellon, ex-BK). Yahoo returns nothing for symbols that no longer trade (SIVB, FRC, ATVI
and PXD all 404), so acquired and failed companies are missing. That survivorship bias favours
the analysts: their buy ratings on SVB and First Republic aren't in the data.

Saved under <data_dir>/analysts/yahoo/<SYMBOL>.parquet (as fetched, raw columns) + source.json.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.config import data_dir

TZ = "America/New_York"
UNIVERSE = 200
COLUMNS = {
    "Firm": "firm",
    "ToGrade": "to_grade",
    "FromGrade": "from_grade",
    "Action": "action",
    "priceTargetAction": "pt_action",
    "currentPriceTarget": "target",
    "priorPriceTarget": "prior_target",
}

# Grade words -> buy / hold / sell, checked sell, then buy, then hold, so "Underperform" and
# "Underweight" are sells, "Sector Outperform" and "Overweight" buys, and only then do "Market
# Perform" and "Equal-Weight" fall through to hold.
_SELL = ("underperform", "underweight", "sell", "reduce", "negative", "cautious")
_BUY = ("buy", "outperform", "overweight", "positive", "accumulate", "add", "top pick")
_HOLD = (
    "hold",
    "neutral",
    "equal",
    "perform",
    "in-line",
    "inline",
    "market weight",
    "sector weight",
    "peer",
    "mixed",
    "fair value",
    "weight",
)


def root() -> Path:
    return data_dir() / "analysts"


def bucket(grade: str | float | None) -> str:
    """Map a broker's rating word to buy / hold / sell ("other" if unknown or empty)."""
    if not isinstance(grade, str) or not grade.strip():
        return "other"
    g = grade.strip().lower()
    for words, label in ((_SELL, "sell"), (_BUY, "buy"), (_HOLD, "hold")):
        if any(w in g for w in words):
            return label
    return "other"


def universe() -> pd.DataFrame:
    """Point-in-time top 200 by market cap at each month-end: date, ticker, cik, market_cap.
    One share class per company (megacap.top_n keys on CIK)."""
    caps = pd.read_parquet(data_dir() / "massive" / "reference" / "market_caps.parquet")
    rows = []
    for d, g in caps.groupby("date"):
        top = M.top_n(g, UNIVERSE)
        rows.append(g[g["ticker"].isin(top.index)].assign(date=d))
    out = pd.concat(rows, ignore_index=True)[["date", "ticker", "cik", "market_cap"]]
    out["date"] = out["date"].astype("datetime64[ns]")
    return out.sort_values(["date", "market_cap"], ascending=[True, False], ignore_index=True)


def symbols(uni: pd.DataFrame) -> pd.DataFrame:
    """One row per CIK: its ticker at its latest month-end in the universe, and the Yahoo
    spelling of it (BRK.B -> BRK-B)."""
    last = uni.sort_values("date").groupby("cik").tail(1)
    out = last[["cik", "ticker"]].rename(columns={"ticker": "symbol"}).reset_index(drop=True)
    out["yahoo"] = out["symbol"].str.replace(".", "-", regex=False)
    return out.sort_values("symbol", ignore_index=True)


def _fetch(yahoo: str) -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(yahoo).upgrades_downgrades
    if df is None or df.empty:
        return pd.DataFrame()
    return df.reset_index()


def download(refresh: bool = False, workers: int = 4) -> pd.DataFrame:
    """Fetch every universe CIK's history (skips symbols already saved unless refresh).
    Returns a coverage table: symbol, rows, status."""
    out_dir = root() / "yahoo"
    out_dir.mkdir(parents=True, exist_ok=True)
    syms = symbols(universe())

    def one(row) -> dict:
        path = out_dir / f"{row.yahoo}.parquet"
        if path.exists() and not refresh:
            return {"symbol": row.symbol, "rows": len(pd.read_parquet(path)), "status": "cached"}
        for attempt in range(3):
            try:
                df = _fetch(row.yahoo)
                break
            except Exception as e:  # network / rate limit: retry, then record
                if attempt == 2:
                    return {"symbol": row.symbol, "rows": 0, "status": f"error {e!s:.60}"}
                time.sleep(5 * (attempt + 1))
        if df.empty:
            return {"symbol": row.symbol, "rows": 0, "status": "empty"}
        df.to_parquet(path, index=False)
        return {"symbol": row.symbol, "rows": len(df), "status": "fetched"}

    with ThreadPoolExecutor(workers) as pool:
        cov = pd.DataFrame(list(pool.map(one, syms.itertuples())))
    meta = {
        "source": "Yahoo Finance upgradeDowngradeHistory via yfinance",
        "fetched_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "symbols": len(syms),
        "with_data": int((cov["rows"] > 0).sum()),
    }
    if refresh or not (root() / "source.json").exists():
        (root() / "source.json").write_bytes(json.dumps(meta, indent=2).encode())
    return cov


def normalize(raw: pd.DataFrame, symbol: str, cik: str) -> pd.DataFrame:
    """Raw yfinance rows -> ts (New York), firm, grades, action, targets (NaN when 0)."""
    df = raw.rename(columns=COLUMNS)
    for c in COLUMNS.values():
        if c not in df:
            df[c] = pd.NA
    ts = pd.to_datetime(df["GradeDate"])
    ts = ts.dt.tz_localize("UTC") if ts.dt.tz is None else ts
    df["ts"] = ts.dt.tz_convert(TZ)
    for c in ("target", "prior_target"):
        v = pd.to_numeric(df[c], errors="coerce")
        df[c] = v.where(v > 0)
    df["action"] = df["action"].fillna("").str.lower()
    df["pt_action"] = df["pt_action"].fillna("")
    df["symbol"], df["cik"] = symbol, cik
    keep = [
        "ts",
        "symbol",
        "cik",
        "firm",
        "action",
        "from_grade",
        "to_grade",
        "pt_action",
        "target",
        "prior_target",
    ]
    return df[keep].drop_duplicates(["ts", "firm", "action", "to_grade", "target"])


def load() -> pd.DataFrame:
    """Every saved action for the universe, sorted by time."""
    syms = symbols(universe())
    parts = []
    for row in syms.itertuples():
        path = root() / "yahoo" / f"{row.yahoo}.parquet"
        if path.exists():
            parts.append(normalize(pd.read_parquet(path), row.symbol, row.cik))
    out = pd.concat(parts, ignore_index=True).sort_values("ts", ignore_index=True)
    out["to_bucket"] = out["to_grade"].map(bucket)
    out["from_bucket"] = out["from_grade"].map(bucket)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--refresh", action="store_true", help="re-fetch symbols already saved")
    args = p.parse_args()
    cov = download(args.refresh)
    print(cov["status"].str.split().str[0].value_counts().to_string())
    missing = cov[cov["rows"] == 0]
    if len(missing):
        print("no data:", " ".join(missing["symbol"]))
    ev = load()
    print(
        f"{len(ev):,} actions on {ev['cik'].nunique()} companies, "
        f"{ev['ts'].min():%Y-%m-%d} .. {ev['ts'].max():%Y-%m-%d}"
    )
    print(ev["action"].value_counts().to_string())


if __name__ == "__main__":
    main()
