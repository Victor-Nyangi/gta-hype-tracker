"""Pure transforms behind launch_week.py, kept apart so the tests can pin them down."""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta

# --- language codes --------------------------------------------------------------------
#
# Twitch tags a stream with one broadcaster language: mostly ISO 639-1 codes, plus
# "zh-hk", "asl" (American Sign Language) and "other". Wikipedia editions are keyed by
# their subdomain, also mostly ISO 639-1. The mapping is identity where both sides use
# the same code, with these exceptions:
#
# - Twitch "zh-hk" (Cantonese / Hong Kong Chinese) -> the "zh" edition, which serves
#   both scripts (zh-yue, the Cantonese edition, is not one the collector tracks).
# - Twitch "asl" and "other" have no edition.
# - Twitch codes with no tracked edition (e.g. sk, tl, ca, ms) stay unmatched.
# - Editions with no Twitch tag (fa, he) only appear on the Wikipedia side.
TWITCH_TO_WIKI_EXCEPTIONS: dict[str, str | None] = {
    "zh-hk": "zh",
    "asl": None,
    "other": None,
}


def twitch_to_wiki(code: str, editions: Iterable[str]) -> str | None:
    """The Wikipedia edition a Twitch language tag maps to, or None if none is tracked."""
    code = code.strip().lower()
    eds = set(editions)
    if code in TWITCH_TO_WIKI_EXCEPTIONS:
        target = TWITCH_TO_WIKI_EXCEPTIONS[code]
        return target if target in eds else None
    return code if code in eds else None


def shares(totals: dict[str, float]) -> dict[str, float]:
    """Each key's share of the sum (0..1). An all-zero input gives all zeros."""
    s = sum(totals.values())
    return {k: (v / s if s else 0.0) for k, v in totals.items()}


def map_twitch_totals(
    twitch: dict[str, float], editions: Iterable[str]
) -> tuple[dict[str, float], float]:
    """Fold Twitch per-language totals onto Wikipedia edition codes.

    Returns (totals per edition, unmatched total). Editions absent from Twitch get 0.
    """
    eds = list(editions)
    out = dict.fromkeys(eds, 0.0)
    unmatched = 0.0
    for code, v in twitch.items():
        target = twitch_to_wiki(code, eds)
        if target is None:
            unmatched += v
        else:
            out[target] += v
    return out, unmatched


# --- time series -----------------------------------------------------------------------


def find_peak(points: Sequence[tuple[datetime, float]]) -> tuple[datetime, float]:
    """The highest value and when it happened; on a tie, the earliest time wins."""
    if not points:
        raise ValueError("no points")
    t, v = min(points, key=lambda p: (-p[1], p[0]))
    return t, v


def index_to_100(series: Sequence[tuple[date, float]], base: date) -> list[tuple[date, float]]:
    """Rebase a series so its value on ``base`` is 100. ``base`` must be in the series."""
    lookup = dict(series)
    if base not in lookup:
        raise KeyError(f"base date {base} not in series")
    b = lookup[base]
    if b == 0:
        raise ZeroDivisionError("base value is 0")
    return [(d, 100.0 * v / b) for d, v in series]


def pct_change(a: float, b: float) -> float:
    """Percent change from a to b."""
    return 100.0 * (b / a - 1.0)


def time_weights(times: Sequence[datetime], max_gap: timedelta) -> list[float]:
    """Hours each sample stands for: the time to the next sample, 0 past ``max_gap``.

    The last sample stands for the median spacing (so a window's last poll still counts).
    Used to turn 5-minute viewer counts into viewer-hours without double-counting the
    occasional extra poll at a restart.
    """
    if not times:
        return []
    gaps = [(b - a) for a, b in itertools.pairwise(times)]
    w = [g.total_seconds() / 3600 if g <= max_gap else 0.0 for g in gaps]
    usable = sorted(x for x in w if x > 0)
    w.append(usable[len(usable) // 2] if usable else 0.0)
    return w


def loglinear_daily_rate(values: Sequence[float]) -> float:
    """Least-squares slope of ln(value) per step, as a fractional change per step.

    -0.10 means the series falls about 10% a step. Needs at least 2 positive values.
    """
    pts = [(i, math.log(v)) for i, v in enumerate(values) if v > 0]
    if len(pts) < 2:
        raise ValueError("need at least 2 positive values")
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    slope = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    return math.exp(slope) - 1.0


def half_life(rate: float) -> float:
    """Steps for a series falling at ``rate`` per step to halve (rate in (-1, 0))."""
    if not -1.0 < rate < 0.0:
        raise ValueError("rate must be in (-1, 0)")
    return math.log(0.5) / math.log(1.0 + rate)


def hour_of_day_profile(points: Sequence[tuple[datetime, float]]) -> dict[int, float]:
    """Mean of value / (that UTC day's mean), by UTC hour. 1.0 = an average hour."""
    by_day: dict[date, list[float]] = defaultdict(list)
    for t, v in points:
        by_day[t.date()].append(v)
    day_mean = {d: sum(vs) / len(vs) for d, vs in by_day.items()}
    acc: dict[int, list[float]] = defaultdict(list)
    for t, v in points:
        m = day_mean[t.date()]
        if m:
            acc[t.hour].append(v / m)
    return {h: sum(xs) / len(xs) for h, xs in sorted(acc.items())}


def spread_labels(values: Sequence[float], gap: float) -> list[float]:
    """Label positions for ascending ``values``, pushed up so neighbours are >= ``gap`` apart."""
    out: list[float] = []
    for v in values:
        out.append(v if not out else max(v, out[-1] + gap))
    return out
