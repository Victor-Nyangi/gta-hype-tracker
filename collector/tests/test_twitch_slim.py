"""The slim (format 2) Twitch payload against the full-page (format 1) one it replaces."""

from __future__ import annotations

import copy
from datetime import UTC, datetime

import pytest
from conftest import load
from synth_twitch import synthetic_pages

from collector import rawstore
from collector.sources import twitch

POLLS_PER_DAY = 288
DAILY_BUDGET = 50_000_000  # bytes of compacted Twitch raw per day


def _full_payload(gta6_pages: list[dict]) -> dict:
    return {
        "games": {
            "gta6": {
                "game_id": "123456789",
                "game_name": "Grand Theft Auto VI",
                "pages": gta6_pages,
                "truncated": True,
                "truncated_reason": "time_budget",
                "elapsed_s": 210.4,
            },
            "gtav": {
                "game_id": "32982",
                "game_name": "Grand Theft Auto V",
                "pages": [load("twitch_streams_gtav.json")],
                "truncated": False,
                "truncated_reason": None,
                "elapsed_s": 0.6,
            },
        }
    }


def _fixture_pages() -> list[dict]:
    return [load("twitch_streams_gta6_page1.json"), load("twitch_streams_gta6_page2.json")]


def _by_key(payload: dict) -> dict[str, twitch.TwitchGameSnapshot]:
    return {s.game_key: s for s in twitch.parse(payload)}


@pytest.mark.parametrize("top_n", [twitch.TOP_N, 12, twitch.TOP_STREAMS])
def test_old_format_and_slim_encoding_give_the_same_snapshot(top_n: int):
    full = _full_payload(_fixture_pages())
    slim = twitch.slim_payload(copy.deepcopy(full["games"]), top_n=top_n)
    assert "format" not in full and slim["format"] == 2
    assert _by_key(slim) == _by_key(full)
    assert _by_key(full)["gta6"].stream_count == 20


def test_slim_payload_keeps_four_fields_and_the_poll_metadata():
    slim = twitch.slim_payload(_full_payload(_fixture_pages())["games"])
    g6 = slim["games"]["gta6"]
    assert "pages" not in g6
    assert g6["page_count"] == 2 and g6["rows"] == 21
    assert g6["truncated"] is True and g6["truncated_reason"] == "time_budget"
    assert g6["elapsed_s"] == 210.4 and g6["game_id"] == "123456789"
    assert all(set(s) == {"id", "user_login", "language", "viewer_count"} for s in g6["streams"])
    counts = [s["viewer_count"] for s in g6["streams"]]
    assert counts == sorted(counts, reverse=True)
    assert g6["tail"] == {}  # 20 streams, all under TOP_N


def test_slim_encoding_dedupes_across_pages_like_the_parser():
    slim = twitch.slim_payload(_full_payload(_fixture_pages())["games"])
    streams = slim["games"]["gta6"]["streams"]
    # pokimane is on both pages (21300, then 21250): once, with the higher reading.
    poki = [s for s in streams if s["id"] == "41000000011"]
    assert poki == [
        {"id": "41000000011", "user_login": "pokimane", "language": "en", "viewer_count": 21300}
    ]
    assert len(streams) == len({s["id"] for s in streams}) == 20
    # ... and the duplicate lands in a tail bucket only once too.
    tail = twitch.slim_payload(_full_payload(_fixture_pages())["games"], top_n=twitch.TOP_STREAMS)
    g6 = tail["games"]["gta6"]
    assert len(g6["streams"]) + sum(c["streams"] for c in g6["tail"].values()) == 20


def test_tail_buckets_sum_exactly_on_a_launch_week_poll():
    pages = synthetic_pages(20_000, dup_every=50)
    distinct: dict[str, dict] = {}
    for p in pages:
        for s in p["data"]:
            if s["id"] not in distinct or s["viewer_count"] > distinct[s["id"]]["viewer_count"]:
                distinct[s["id"]] = s
    full = _full_payload(pages)
    slim = twitch.slim_payload(copy.deepcopy(full["games"]))
    g6 = slim["games"]["gta6"]
    assert g6["rows"] == sum(len(p["data"]) for p in pages) > len(distinct) == 20_000
    assert len(g6["streams"]) == twitch.TOP_N
    tail_streams = sum(c["streams"] for c in g6["tail"].values())
    tail_viewers = sum(c["viewers"] for c in g6["tail"].values())
    assert len(g6["streams"]) + tail_streams == len(distinct)
    assert sum(s["viewer_count"] for s in g6["streams"]) + tail_viewers == sum(
        s["viewer_count"] for s in distinct.values()
    )
    # every tail stream ranks below every kept one
    assert min(s["viewer_count"] for s in g6["streams"]) >= max(
        s["viewer_count"]
        for s in sorted(distinct.values(), key=lambda s: -s["viewer_count"])[twitch.TOP_N :]
    )
    # per language too: "" and "other" both count as "other", as before
    a, b = _by_key(full)["gta6"], _by_key(slim)["gta6"]
    assert a == b
    assert "" in g6["tail"] and "other" in b.by_language and "" not in b.by_language


def test_a_slim_launch_week_poll_fits_the_daily_budget(tmp_path):
    """58k streams on ~580 pages, written and compacted like the collector does, x288."""
    full = _full_payload(synthetic_pages(58_000))
    ts = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    path = rawstore.write_raw(tmp_path, "twitch", ts, {}, twitch.slim_payload(full["games"]))
    assert path is not None
    rawstore.compact_day(tmp_path, "twitch", ts.date())
    per_day = path.with_suffix(".json.gz").stat().st_size * POLLS_PER_DAY
    assert per_day < DAILY_BUDGET
    doc = rawstore.read_raw(path.with_suffix(".json.gz"))
    assert _by_key(doc.payload) == _by_key(full)


def test_slim_payload_keeps_at_least_the_listed_top_streams():
    with pytest.raises(ValueError, match="top_n"):
        twitch.slim_payload(_full_payload(_fixture_pages())["games"], top_n=9)


def test_unknown_payload_format_is_refused():
    with pytest.raises(ValueError, match="format"):
        twitch.parse({"format": 3, "games": {}})
