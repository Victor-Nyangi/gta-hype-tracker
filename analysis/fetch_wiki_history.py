"""Fetch daily Wikipedia pageviews for the GTA VI article, 2022-01-01 to 2026-11-29.

Same editions and titles as the collector (the 30 (lang, title) pairs in the frozen
``wiki_daily``, which the collector resolved from the Wikidata item's sitelinks), and the
same endpoint and filters: Wikimedia REST pageviews per-article, all-access, agent=user,
daily. One request per edition, a second apart, with a descriptive User-Agent.

Network only here; ``launch_week.py`` reads the Parquet this writes and runs offline.

    uv run python fetch_wiki_history.py
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import quote

import duckdb

DATA = Path(__file__).resolve().parent / "data" / "2026-11-30"
OUT = DATA / "wiki_history.parquet"
START = date(2022, 1, 1)
END = date(2026, 11, 29)
PAGEVIEWS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
USER_AGENT = (
    "gta-hype-tracker-analysis/0.1 (+https://github.com/Victor-Nyangi/gta-hype-tracker) urllib"
)
GAP_S = 1.0


def article_path(title: str) -> str:
    return quote(title.replace(" ", "_"), safe="")


def get(url: str) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, {}
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(10 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def main() -> None:
    con = duckdb.connect()
    editions = con.execute(
        f"SELECT DISTINCT lang, project, title FROM read_parquet('{DATA / 'wiki_daily.parquet'}')"
        " ORDER BY lang"
    ).fetchall()
    fetched_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    rows = []
    for i, (lang, project, title) in enumerate(editions):
        if i:
            time.sleep(GAP_S)
        url = (
            f"{PAGEVIEWS}/{project}/all-access/user/{article_path(title)}"
            f"/daily/{START:%Y%m%d}/{END:%Y%m%d}"
        )
        status, body = get(url)
        items = body.get("items", [])
        for it in items:
            day = datetime.strptime(it["timestamp"][:8], "%Y%m%d").date()
            rows.append((project, lang, title, day, int(it["views"]), fetched_at))
        first = items[0]["timestamp"][:8] if items else "-"
        print(f"{lang:>3} {status} {len(items):5d} days from {first}")
    con.execute(
        "CREATE TABLE h (project VARCHAR, lang VARCHAR, title VARCHAR, day DATE,"
        " views BIGINT, fetched_at TIMESTAMP)"
    )
    con.executemany("INSERT INTO h VALUES (?, ?, ?, ?, ?, ?)", rows)
    con.execute(
        f"COPY (SELECT * FROM h ORDER BY lang, day) TO '{OUT}' (FORMAT parquet, COMPRESSION zstd)"
    )
    print(f"{len(rows)} rows -> {OUT}")


if __name__ == "__main__":
    main()
