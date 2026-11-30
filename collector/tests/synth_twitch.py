"""A realistic synthetic Twitch poll: what a launch-week GTA VI category looked like.

Helix pages of 100 streams with every field Helix returns (title, tags, thumbnail URL, ...),
viewer counts on a steep rank curve (a few huge streams, tens of thousands with 0-5
viewers), and a small share of streams served twice as the ranking shifts while paging.
Used by the size test and to measure raw bytes per day.
"""

from __future__ import annotations

import base64
import random
import string
from typing import Any

GTA6 = "123456789"
GTA6_NAME = "Grand Theft Auto VI"

LANGS = [
    ("en", 40),
    ("es", 12),
    ("pt", 9),
    ("de", 7),
    ("fr", 6),
    ("ru", 5),
    ("ja", 4),
    ("ko", 3),
    ("it", 3),
    ("pl", 3),
    ("tr", 2),
    ("zh", 2),
    ("ar", 1),
    ("other", 1),
    ("", 1),
]
TAGS = [
    "English", "Español", "Português", "Deutsch", "Français", "Русский", "日本語", "한국어",
    "Italiano", "Polski", "Türkçe", "中文", "GTA6", "GTAVI", "Roleplay", "RP", "FirstPlaythrough",
    "Blind", "Chill", "Funny", "Speedrun", "NoBackseating", "Interactive", "Community", "PS5",
    "XboxSeriesX", "Leonida", "ViceCity", "Story", "LaunchDay", "Gaming", "Mature", "18plus",
    "Variety", "Competitive", "Casual", "Vtuber", "Music", "Talk", "Drops",
]  # fmt: skip


def _word(rng: random.Random) -> str:
    return "".join(rng.choices(string.ascii_lowercase, k=rng.randint(2, 9)))


def synthetic_pages(
    n_streams: int = 58_000, *, seed: int = 6, dup_every: int = 200, per_page: int = 100
) -> list[dict[str, Any]]:
    """Helix ``/streams`` pages for one category, sorted by viewers like Helix serves them.

    Every ``dup_every``-th stream is served again on the next page with a slightly lower
    count, as happens when the ranking shifts mid-poll."""
    rng = random.Random(seed)
    vocab = [_word(rng) for _ in range(3000)] + ["GTA", "VI", "Leonida", "!discord", "|", "🔴"]
    langs, weights = zip(*LANGS, strict=True)
    ids = rng.sample(range(40_000_000_000, 49_999_999_999), n_streams)
    logins: set[str] = set()
    streams: list[dict[str, Any]] = []
    for rank in range(1, n_streams + 1):
        while True:
            login = _word(rng) + rng.choice(["", "", str(rng.randint(0, 9999)), "_tv", "ttv"])
            if login not in logins:
                logins.add(login)
                break
        viewers = int(250_000 / rank**1.25) + rng.randint(0, 3)
        lang = rng.choices(langs, weights)[0]
        streams.append(
            {
                "id": str(ids[rank - 1]),
                "user_id": str(rng.randint(10_000_000, 1_299_999_999)),
                "user_login": login,
                "user_name": login.capitalize(),
                "game_id": GTA6,
                "game_name": GTA6_NAME,
                "type": "live",
                "title": " ".join(rng.choices(vocab, k=rng.randint(3, 14))),
                "tags": rng.sample(TAGS, rng.randint(1, 6)),
                "viewer_count": viewers,
                "started_at": f"2026-11-{rng.randint(19, 20)}T{rng.randint(0, 23):02d}:"
                f"{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}Z",
                "language": lang,
                "thumbnail_url": "https://static-cdn.jtvnw.net/previews-ttv/live_user_"
                f"{login}-{{width}}x{{height}}.jpg",
                "tag_ids": [],
                "is_mature": rng.random() < 0.4,
            }
        )
    served: list[dict[str, Any]] = []
    for i, s in enumerate(streams):
        served.append(s)
        if dup_every and i % dup_every == dup_every - 1:
            served.append({**s, "viewer_count": max(0, s["viewer_count"] - 1)})
    pages = []
    for start in range(0, len(served), per_page):
        cursor = base64.b64encode(rng.randbytes(90)).decode()
        last = start + per_page >= len(served)
        pages.append(
            {
                "data": served[start : start + per_page],
                "pagination": {} if last else {"cursor": cursor},
            }
        )
    return pages
