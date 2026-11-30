"""Copy the analysis tables from a collector export into ``data/<snapshot>/``.

One-off, kept for provenance: the frozen Parquet files are committed, so the build never
needs the export. ``top_streams`` is dropped from twitch_snapshots (it names individual
streamers; we publish aggregates only), and raw_files / youtube_stats are left out.

    uv run python freeze_data.py /path/to/gta-export
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

SNAPSHOT = "2026-11-30"
OUT = Path(__file__).resolve().parent / "data" / SNAPSHOT

# table -> SELECT list (anything not listed is not copied)
TABLES = {
    "twitch_snapshots": (
        "fetched_at, game_key, game_id, game_name, total_viewers, stream_count, pages, truncated"
    ),
    "twitch_by_language": "*",
    "steam_players": "*",
    "steam_reviews": "*",
    "wiki_daily": "*",
    "daily_prices": "*",
}
ORDER = {
    "twitch_snapshots": "fetched_at, game_key",
    "twitch_by_language": "fetched_at, game_key, language",
    "steam_players": "fetched_at, app_id",
    "steam_reviews": "fetched_at, app_id",
    "wiki_daily": "lang, day",
    "daily_prices": "symbol, day",
}


def main(export: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for table, cols in TABLES.items():
        src = export / f"{table}.parquet"
        dst = OUT / f"{table}.parquet"
        con.execute(
            f"COPY (SELECT {cols} FROM read_parquet('{src}') ORDER BY {ORDER[table]})"
            f" TO '{dst}' (FORMAT parquet, COMPRESSION zstd)"
        )
        n = con.execute(f"SELECT count(*) FROM read_parquet('{dst}')").fetchone()[0]
        print(f"{table}: {n} rows -> {dst.relative_to(OUT.parent.parent)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: freeze_data.py <export dir>")
    main(Path(sys.argv[1]))
