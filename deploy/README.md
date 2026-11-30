# Deploying the collector

Two containers on the shared box, behind snapcount's existing Traefik:

- `collector`: `collector run`, writing to the `gta-data` volume
  (`raw/` snapshots, `cache/`, `signals.duckdb`, `public/signals.json`).
- `data`: Caddy serving only the volume's `public/` directory, read-only, with
  `Access-Control-Allow-Origin: *` and `Cache-Control: public, max-age=60` (mounted at
  `/srv/gta`, because the Caddy image keeps its own state in `/data`).
  Traefik routes `https://$DATA_DOMAIN/` to it with the `le` cert resolver.

Nothing here publishes a port: Traefik reaches `data` over its own Docker network.

## Before you start

1. DNS: an A record for the data hostname (e.g. `gta-data.nyangi.dev`) pointing at the box.
2. Credentials, if you have them (every one is optional; a source without them is skipped):
   - Twitch: create an app at dev.twitch.tv/console (any OAuth redirect, e.g.
     `http://localhost`), copy the client id and generate a client secret.
   - YouTube: a Data API v3 key from console.cloud.google.com (restrict it to that API).
   - Alpha Vantage (share prices): a free key from alphavantage.co/support/#api-key, as
     `ALPHA_VANTAGE_API_KEY`. The free tier allows 25 requests a day; the collector uses 4
     (once a day at `PRICES_AT_HOUR_UTC`:`PRICES_AT_MINUTE_UTC`, default 22:30 UTC), one
     per ticker. The tickers are `PRICES_TICKERS` (optional, default
     `TTWO,RBLX,SONY,QQQ`: subject first, market baseline last, peers between; see
     `collector/README.md`).
   - Steam and Wikipedia need nothing.

## Steps on the box

```sh
# 1. Clone next to snapcount
git clone <this repo's URL> ~/gta-hype-tracker
cd ~/gta-hype-tracker

# 2. Find the network snapcount's Traefik is on. It is the compose project's default
#    network, not a named external one, so its name depends on snapcount's project name.
docker ps --format '{{.Names}}' | grep -i proxy
docker inspect <that proxy container> \
  --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}'
#    -> e.g. snapcount_default

# 3. Configure
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
$EDITOR deploy/.env        # DATA_DOMAIN, TRAEFIK_NETWORK, and any keys you have

# 4. Build and start
docker compose -f deploy/compose.yml up -d --build

# 5. One-off: backfill Wikipedia daily views since Feb 2022 (about 30 small requests)
docker compose -f deploy/compose.yml exec collector collector backfill
docker compose -f deploy/compose.yml exec collector collector derive
```

`deploy/.env` sits next to `compose.yml`, which is where Compose looks for it when run with
`-f deploy/compose.yml`, and the collector reads the same file through `env_file`.

## Checking it

```sh
docker compose -f deploy/compose.yml ps                    # collector should turn "healthy"
docker compose -f deploy/compose.yml logs -f collector     # one line per job
docker compose -f deploy/compose.yml logs --tail 50 data

curl -sS https://$DATA_DOMAIN/signals.json | head -c 400; echo
curl -sSI https://$DATA_DOMAIN/signals.json | grep -iE 'access-control|cache-control|content-type'
```

A healthy log looks like:

```
INFO  collector starting: data_dir=/data jobs=[twitch/5m, steam/5m, youtube/60m, wikipedia/1440m, compact/1440m]
INFO  twitch ok in 6.2s: gta6 1843211 viewers / 9120 streams (92 pages); gtav 41022 -> raw/twitch/...
INFO  steam ok in 2.3s: 7/7 apps; gtav 73545, cs2 956208 -> raw/steam/date=.../181322.json
INFO  derive ok in 0.4s: ingested {'twitch': 1, 'steam': 1} -> public/signals.json
```

`prices has data; next run 2026-11-21 22:30 UTC` at startup means share prices were fetched
before: they are only fetched at startup while there are none, so restarts do not use up the
free Alpha Vantage allowance. `prices no new data ...; kept the last good data` is a rate
limit or a refusal (HTTP 200 with a message and no closes); the chart keeps what it had.

`twitch skipped: TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET not set (will not log this again)`
means the source is off, not broken. Add the keys to `deploy/.env` and
`docker compose -f deploy/compose.yml up -d` to pick them up.

## Updating

```sh
git pull
docker compose -f deploy/compose.yml up -d --build
# after a parsing change, reload all raw history into fresh tables:
docker compose -f deploy/compose.yml exec collector collector derive --rebuild
```

After changing the share-price tickers (`PRICES_TICKERS` in `deploy/.env`, or a new
default), the next derive (within 5 minutes) publishes only the new list, and a new
symbol's closes arrive with the daily 22:30 UTC fetch. To fetch them now (4 of the day's
25 Alpha Vantage requests):

```sh
docker compose -f deploy/compose.yml exec -e COLLECTOR_SOURCES=prices collector collector once
```

## Disk

Twitch is the only large source. Since the slim format (`format: 2` in each Twitch
payload: top 1,000 streams plus per-language buckets), a launch-week poll of ~58k streams
is ~160 KB, about 10 MB a day once compacted. Before it, every Helix page was stored
verbatim: ~25 MB a poll, ~0.7 GB a day even gzipped. The daily `compact` job gzips each
finished day's raw files (roughly a 5-10x saving), and derive reads both forms and both
formats. Compaction runs on a background thread at 00:10 UTC, so it no longer delays the
next poll (it used to, which was the nightly ~00:10 gap); it logs `compact ok ...: started
in the background` and, when finished, `compact done in Ns: gzipped N raw files`. Check with:

```sh
docker run --rm -v gta-hype-tracker_gta-data:/data alpine du -sh /data/raw/*
# per day, to see where the full-page days end:
docker run --rm -v gta-hype-tracker_gta-data:/data alpine sh -c 'du -sh /data/raw/twitch/date=*'
df -h /var/lib/docker
```

Old full-page Twitch files are not rewritten or deleted by anything. They are what
`derive --rebuild` rebuilds the pre-change history from, so once you have exported them
(the `tar` below) and checked the archive, you can prune them on the box by hand if the disk
needs it, e.g. one day at a time with
`rm -r /data/raw/twitch/date=YYYY-MM-DD` inside the same `alpine` mount. After pruning,
do not run `derive --rebuild` (it would drop those days from the database); the incremental
derive keeps what it already loaded.

Raw snapshots are the only irreplaceable part (the APIs only return current values). To copy
them off the box:

```sh
docker run --rm -v gta-hype-tracker_gta-data:/data -v "$PWD":/out alpine \
  tar czf /out/gta-raw-$(date -u +%Y%m%d).tgz -C /data raw
```
