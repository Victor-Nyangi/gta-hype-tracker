"""The event dates and launch time are read from the repo, not typed in here."""

from datetime import date, datetime

import launch_week


def test_milestones_come_from_the_site_timeline():
    events = dict(launch_week.milestones())
    assert events["Launch"] == date(2026, 11, 19)
    assert events["Trailer 1"] == date(2023, 12, 5)
    assert events["Trailer 2"] == date(2025, 5, 6)
    assert {"Delay to May 26", "Delay to Nov 19"} <= set(events)


def test_launch_time_from_collector_config():
    assert launch_week.launch_at() == datetime(2026, 11, 19, 5, 0)


def test_frozen_twitch_has_no_streamer_names():
    con = launch_week.connect()
    cols = [r[0] for r in con.execute("DESCRIBE twitch_snapshots").fetchall()]
    assert "top_streams" not in cols
