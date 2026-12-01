"""Read each Quarterly Refunding press release's publication date from home.treasury.gov.

    uv run python research/diversifiers/refunding_bonds/scrape_dates.py

ids.txt maps quarter -> statement and borrowing-estimates press-release IDs (from Treasury's
quarterly refunding archive pages). Writes refunding_dates.csv: the date and time on each page
and its title, so every date can be checked against the source.
"""

from __future__ import annotations

import re
import time
import urllib.request
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
URL = "https://home.treasury.gov/news/press-releases/{}"
WHEN = re.compile(r"<time datetime=\"?([0-9T:+-]+)")
TITLE = re.compile(r"<title>([^<|]+)")


def read(pid: str) -> tuple[str | None, str | None]:
    req = urllib.request.Request(URL.format(pid), headers={"User-Agent": "Mozilla/5.0 research"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf-8", "replace")
    w, t = WHEN.search(html), TITLE.search(html)
    return (w.group(1) if w else None), (t.group(1).strip() if t else None)


def main() -> None:
    rows = []
    for line in (HERE / "ids.txt").read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        quarter, stmt, est = line.split()
        row = {"quarter": quarter, "statement_id": stmt, "estimates_id": est}
        for kind, pid in (("statement", stmt), ("estimates", est)):
            if pid == "-":
                continue
            try:
                when, title = read(pid)
            except Exception as exc:  # noqa: BLE001 - record and move on
                when, title = None, f"ERROR {exc!r}"
            row[f"{kind}_time"], row[f"{kind}_title"] = when, title
            time.sleep(1.0)
        rows.append(row)
        print(quarter, row.get("statement_time"), row.get("estimates_time"), flush=True)
    pd.DataFrame(rows).to_csv(HERE / "refunding_dates.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
