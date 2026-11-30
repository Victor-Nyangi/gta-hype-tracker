# Frozen data

`2026-11-30/` is a snapshot of the collector's `signals.duckdb` on the production box,
exported to Parquet at 2026-11-30 00:45 UTC, plus one table fetched separately. The build
(`launch_week.py`) reads only these files, so it runs offline and gives the same output
every time.

All timestamps are naive UTC.

| File | Rows | What | Source | Span |
|---|---:|---|---|---|
| `twitch_snapshots.parquet` | 5,890 | one row per poll per category: total viewers, stream count, pages read, `truncated` | Twitch Helix `/streams`, GTA VI and GTA V categories, every 5 min | 2026-11-19 19:39 to 2026-11-30 00:45 |
| `twitch_by_language.parquet` | 166,538 | per poll, viewers and streams per broadcaster language | same polls | same |
| `steam_players.parquet` | 20,699 | concurrent players for 7 apps | Steam `GetNumberOfCurrentPlayers`, every 5 min | 2026-11-19 18:47 to 2026-11-30 00:45 |
| `steam_reviews.parquet` | 266 | positive / negative review totals, reviews in the last 7 days | Steam store `appreviewhistogram`, every 6 h | from 2026-11-21 |
| `wiki_daily.parquet` | 600 | daily views of the GTA VI article in 30 language editions | Wikimedia Pageviews per-article, `all-access`, `user` | 2026-11-09 to 2026-11-28 |
| `daily_prices.parquet` | 516 | daily closes, unadjusted | Alpha Vantage `TIME_SERIES_DAILY`, `compact` | TTWO, SONY, RBLX, QQQ 2026-07-02 to 2026-11-27; EA 2026-03-12 to 2026-08-04 |
| `wiki_history.parquet` | 35,177 | as `wiki_daily`, longer | same endpoint, fetched by `fetch_wiki_history.py` on 2026-11-30 | 2022-01-01 to 2026-11-29 |

The collector is `collector/` in this repo (see `collector/README.md` for the sources,
cadence and how a snapshot is marked truncated).

## What was changed on the way in

- `twitch_snapshots` has no `top_streams` column: it named individual streamers, and this
  analysis publishes aggregates only.
- `raw_files` (the collector's bookkeeping) and `youtube_stats` (empty: no YouTube key was
  ever set) were left out.
- Nothing else was edited. `freeze_data.py` is the copy step, kept for provenance; it
  needs the export, the build does not.

## Secrets

None. These tables hold derived values only: no request URLs, query strings, client ids,
keys or tokens (those never reach the collector's tables; the raw store, which keeps
request metadata without credentials, is not part of this snapshot).

## Licences and credits

- Wikipedia page views: Wikimedia Foundation, CC0.
- Twitch, Steam and Alpha Vantage figures are factual measurements taken from their public
  APIs under each service's terms; they are republished here as aggregates.
