import math
from datetime import date, datetime, timedelta

import pytest

from transforms import (
    find_peak,
    half_life,
    hour_of_day_profile,
    index_to_100,
    loglinear_daily_rate,
    map_twitch_totals,
    pct_change,
    shares,
    spread_labels,
    time_weights,
    twitch_to_wiki,
)

EDITIONS = ["en", "es", "zh", "pt", "fa", "he", "no"]


# --- language mapping ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("en", "en"),
        ("ES", "es"),
        ("zh", "zh"),
        ("zh-hk", "zh"),  # Hong Kong Chinese folds into the zh edition
        ("no", "no"),
        ("asl", None),  # sign language: no edition
        ("other", None),
        ("sk", None),  # a real edition, but not one we track
        ("tl", None),
    ],
)
def test_twitch_to_wiki(code, expected):
    assert twitch_to_wiki(code, EDITIONS) == expected


def test_zh_hk_unmatched_when_zh_not_tracked():
    assert twitch_to_wiki("zh-hk", ["en"]) is None


def test_map_twitch_totals_folds_and_counts_unmatched():
    totals, unmatched = map_twitch_totals(
        {"en": 100, "zh": 10, "zh-hk": 5, "asl": 2, "other": 3, "sk": 1}, EDITIONS
    )
    assert totals["en"] == 100
    assert totals["zh"] == 15
    assert totals["fa"] == 0 and totals["he"] == 0  # editions with no Twitch tag
    assert unmatched == 6
    assert sum(totals.values()) + unmatched == 121  # nothing lost


def test_shares_sum_to_one_and_handle_zero():
    s = shares({"a": 1, "b": 3})
    assert s == {"a": 0.25, "b": 0.75}
    assert shares({"a": 0, "b": 0}) == {"a": 0.0, "b": 0.0}


# --- peak detection --------------------------------------------------------------------


def test_find_peak_highest_value():
    t0 = datetime(2026, 11, 19, 20)
    pts = [(t0, 5.0), (t0 + timedelta(minutes=5), 9.0), (t0 + timedelta(minutes=10), 7.0)]
    assert find_peak(pts) == (t0 + timedelta(minutes=5), 9.0)


def test_find_peak_tie_takes_earliest_even_if_unordered():
    t0 = datetime(2026, 11, 19, 20)
    late, early = t0 + timedelta(hours=1), t0
    assert find_peak([(late, 9.0), (early, 9.0)]) == (early, 9.0)


def test_find_peak_empty():
    with pytest.raises(ValueError):
        find_peak([])


# --- indexing --------------------------------------------------------------------------


def test_index_to_100():
    s = [(date(2026, 7, 2), 50.0), (date(2026, 7, 3), 55.0), (date(2026, 7, 6), 40.0)]
    out = index_to_100(s, date(2026, 7, 2))
    assert [round(v, 6) for _, v in out] == [100.0, 110.0, 80.0]
    assert [d for d, _ in out] == [d for d, _ in s]


def test_index_to_100_mid_base_and_errors():
    s = [(date(2026, 7, 2), 50.0), (date(2026, 7, 3), 25.0)]
    assert index_to_100(s, date(2026, 7, 3))[0][1] == 200.0
    with pytest.raises(KeyError):
        index_to_100(s, date(2026, 7, 4))
    with pytest.raises(ZeroDivisionError):
        index_to_100([(date(2026, 7, 2), 0.0)], date(2026, 7, 2))


def test_pct_change():
    assert pct_change(200, 210) == pytest.approx(5.0)
    assert pct_change(100, 90) == pytest.approx(-10.0)


# --- time weighting, decay, rhythm -----------------------------------------------------


def test_time_weights_caps_gaps_and_extra_polls():
    t0 = datetime(2026, 11, 21, 6)
    times = [
        t0,
        t0 + timedelta(minutes=1),  # restart poll a minute later
        t0 + timedelta(minutes=5),
        t0 + timedelta(minutes=10),
        t0 + timedelta(minutes=40),  # 30-minute hole
    ]
    w = time_weights(times, timedelta(minutes=15))
    assert w[:4] == pytest.approx([1 / 60, 4 / 60, 5 / 60, 0.0])
    assert w[4] == pytest.approx(4 / 60)  # median of the usable gaps


def test_loglinear_rate_and_half_life():
    vals = [1000 * 0.8**i for i in range(8)]
    rate = loglinear_daily_rate(vals)
    assert rate == pytest.approx(-0.2)
    assert half_life(rate) == pytest.approx(math.log(0.5) / math.log(0.8))
    with pytest.raises(ValueError):
        half_life(0.1)


def test_hour_of_day_profile_normalises_per_day():
    # Day 2 is ten times bigger than day 1 but has the same shape: the profile ignores scale.
    pts = []
    for day, scale in ((date(2026, 11, 22), 1), (date(2026, 11, 23), 10)):
        for h, v in ((0, 1.0), (12, 3.0)):
            pts.append((datetime.combine(day, datetime.min.time()) + timedelta(hours=h), v * scale))
    prof = hour_of_day_profile(pts)
    assert prof == pytest.approx({0: 0.5, 12: 1.5})


def test_spread_labels():
    assert spread_labels([100.0, 101.0, 120.0], 7) == [100.0, 107.0, 120.0]
    # float values that would loop forever with "while gap < 7: bump" still terminate
    assert spread_labels([126.5, 126.50000001, 126.5000001], 7) == pytest.approx(
        [126.5, 133.5, 140.5]
    )
