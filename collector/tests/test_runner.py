from __future__ import annotations

import logging
import threading
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from collector import rawstore
from collector.config import Config
from collector.runner import DAY, FIVE_MIN, HOUR, Job, Runner
from collector.sources import Fetched, SourceUnavailable


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class OkSource:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[datetime] = []

    def missing_credentials(self):
        return None

    def fetch(self, client, now):
        self.calls.append(now)
        return Fetched(request={"n": len(self.calls)}, payload={"apps": {}}, summary="fine")


class BoomSource(OkSource):
    def fetch(self, client, now):
        self.calls.append(now)
        raise httpx.ConnectError("connection refused")


class NoKeySource(OkSource):
    def missing_credentials(self):
        return "NO_KEY not set"


def make(cfg: Config, sources, start: datetime):
    clock = FakeClock(start)
    derives: list[datetime] = []
    runner = Runner(
        cfg,
        sources,
        client=httpx.Client(),
        clock=clock,
        sleep=clock.sleep,
        derive_fn=lambda c, now: derives.append(now),
    )
    return runner, clock, derives


def test_slots_align_to_the_wall_clock():
    job = Job("x", FIVE_MIN, 0, lambda now: "")
    assert job.next_slot_after(datetime(2026, 11, 19, 21, 3, 7, tzinfo=UTC)) == datetime(
        2026, 11, 19, 21, 5, tzinfo=UTC
    )
    assert job.next_slot_after(datetime(2026, 11, 19, 21, 5, tzinfo=UTC)) == datetime(
        2026, 11, 19, 21, 10, tzinfo=UTC
    )
    daily = Job("w", DAY, 6 * HOUR, lambda now: "")
    assert daily.next_slot_after(datetime(2026, 11, 19, 21, 0, tzinfo=UTC)) == datetime(
        2026, 11, 20, 6, 0, tzinfo=UTC
    )


def test_failing_source_does_not_stop_the_others(cfg: Config, caplog):
    steam, boom = OkSource("steam"), BoomSource("twitch")
    runner, _clock, derives = make(cfg, [boom, steam], datetime(2026, 11, 19, 21, 3, tzinfo=UTC))
    with caplog.at_level(logging.INFO, logger="collector"):
        runner.loop(max_cycles=3, install_signals=False)
    # startup run + three 5-minute slots (21:05, 21:10, 21:15)
    assert len(boom.calls) == 4 and len(steam.calls) == 4
    assert len(derives) == 4
    assert sum("twitch FAILED" in r.message for r in caplog.records) == 4
    assert sum("steam ok" in r.message for r in caplog.records) == 4
    files = sorted((cfg.raw_dir / "steam").rglob("*.json"))
    assert [f.name for f in files] == ["210300.json", "210500.json", "211000.json", "211500.json"]
    assert not (cfg.raw_dir / "twitch").exists()


def test_skipped_source_logs_once(cfg: Config, caplog):
    nokey, steam = NoKeySource("youtube"), OkSource("steam")
    runner, _clock, _ = make(cfg, [nokey, steam], datetime(2026, 11, 19, 21, 0, tzinfo=UTC))
    with caplog.at_level(logging.INFO, logger="collector"):
        runner.loop(max_cycles=2, install_signals=False)
    skipped = [r for r in caplog.records if "youtube skipped" in r.message]
    assert len(skipped) == 1 and "NO_KEY not set" in skipped[0].message
    assert nokey.calls == []


def test_derive_failure_is_survived(cfg: Config, caplog):
    steam = OkSource("steam")
    clock = FakeClock(datetime(2026, 11, 19, 21, 0, tzinfo=UTC))

    def bad_derive(c, now):
        raise RuntimeError("disk full")

    runner = Runner(
        cfg, [steam], client=httpx.Client(), clock=clock, sleep=clock.sleep, derive_fn=bad_derive
    )
    with caplog.at_level(logging.INFO, logger="collector"):
        runner.loop(max_cycles=2, install_signals=False)
    assert len(steam.calls) == 3
    assert sum("derive FAILED" in r.message for r in caplog.records) == 3


def test_hourly_and_daily_jobs_run_on_their_slots(cfg: Config):
    steam, yt, wiki = OkSource("steam"), OkSource("youtube"), OkSource("wikipedia")
    runner, _clock, _derives = make(
        cfg, [steam, yt, wiki], datetime(2026, 11, 19, 21, 58, tzinfo=UTC)
    )
    runner.loop(max_cycles=13, install_signals=False)  # 22:00 ... 23:00
    assert len(steam.calls) == 14
    assert [c.strftime("%H:%M") for c in yt.calls] == ["21:58", "22:00", "23:00"]
    assert len(wiki.calls) == 1  # startup only; the next 6-hourly slot is 00:00


def test_source_unavailable_mid_run_is_a_skip(cfg: Config):
    class LateNoCategory(OkSource):
        def fetch(self, client, now):
            raise SourceUnavailable("no category yet")

    s = LateNoCategory("twitch")
    runner, _, _ = make(cfg, [s], datetime(2026, 11, 19, 21, 0, tzinfo=UTC))
    assert runner.run_due(runner.clock(), all_jobs=True) == ["twitch", "compact"]


def test_wikipedia_runs_every_six_hours_and_triggers_derive(cfg: Config):
    wiki = OkSource("wikipedia")
    runner, _clock, derives = make(cfg, [wiki], datetime(2026, 11, 19, 21, 30, tzinfo=UTC))
    runner.loop(max_cycles=4, install_signals=False)
    times = [c.strftime("%d %H:%M") for c in wiki.calls]
    assert times == ["19 21:30", "20 00:00", "20 06:00", "20 12:00"]
    assert len(derives) == 4


def test_wikipedia_cadence_is_configurable(tmp_path):
    cfg = Config.from_env({"DATA_DIR": str(tmp_path), "WIKI_EVERY_HOURS": "24"})
    runner, _, _ = make(cfg, [OkSource("wikipedia")], datetime(2026, 11, 19, 21, 0, tzinfo=UTC))
    wiki_job = next(j for j in runner.jobs if j.name == "wikipedia")
    assert (wiki_job.period_s, wiki_job.offset_s) == (DAY, 6 * HOUR)  # the old daily 06:00
    with pytest.raises(ValueError, match="WIKI_EVERY_HOURS"):
        Config.from_env({"DATA_DIR": str(tmp_path), "WIKI_EVERY_HOURS": "5"})


def test_compaction_runs_off_the_loop_and_does_not_delay_the_next_poll(
    cfg: Config, monkeypatch: pytest.MonkeyPatch, caplog
):
    """The nightly 00:10 gap: compaction used to run inline after the 00:10 poll, and a
    day of full-page Twitch files took minutes, so the 00:15 poll was missed."""
    release, started = threading.Event(), threading.Event()
    seen: list[date] = []

    def slow_compact(raw_dir, today):
        seen.append(today)
        started.set()
        release.wait(10)
        return 288

    monkeypatch.setattr(rawstore, "compact_before", slow_compact)
    tw = OkSource("twitch")
    runner, clock, _ = make(cfg, [tw], datetime(2026, 11, 23, 0, 10, tzinfo=UTC))
    with caplog.at_level(logging.INFO, logger="collector"):
        assert runner.run_due(runner.clock(), all_jobs=True) == ["twitch", "compact"]
        assert started.wait(5)
        # compaction is still going; the loop carries on with the 00:15 poll on time
        clock.now = datetime(2026, 11, 23, 0, 15, tzinfo=UTC)
        assert runner.run_due(runner.clock()) == ["twitch"]
        # a second compact slot while the first still runs does not start another
        assert "not started again" in runner._compact_job(runner.clock())
        assert not runner.wait_for_background(timeout=0.01)
        release.set()
        assert runner.wait_for_background(timeout=5)
    assert [c.strftime("%H:%M") for c in tw.calls] == ["00:10", "00:15"]
    assert seen == [date(2026, 11, 23)]
    assert any("compact ok" in r.message and "background" in r.message for r in caplog.records)
    assert any("compact done" in r.message and "288" in r.message for r in caplog.records)


def test_background_compaction_gzips_earlier_days(cfg: Config):
    yesterday = datetime(2026, 11, 22, 23, 55, tzinfo=UTC)
    rawstore.write_raw(cfg.raw_dir, "steam", yesterday, {}, {"apps": {}})
    runner, _, _ = make(cfg, [OkSource("steam")], datetime(2026, 11, 23, 0, 10, tzinfo=UTC))
    runner.run_due(runner.clock(), all_jobs=True)
    assert runner.wait_for_background(timeout=5)
    day = cfg.raw_dir / "steam" / "date=2026-11-22"
    assert [p.name for p in day.iterdir()] == ["235500.json.gz"]
    today = cfg.raw_dir / "steam" / "date=2026-11-23"
    assert [p.name for p in today.iterdir()] == ["001000.json"]  # today is left alone


def test_compaction_failure_is_logged_not_raised(
    cfg: Config, monkeypatch: pytest.MonkeyPatch, caplog
):
    def boom(raw_dir, today):
        raise OSError("disk full")

    monkeypatch.setattr(rawstore, "compact_before", boom)
    runner, _, _ = make(cfg, [], datetime(2026, 11, 23, 0, 10, tzinfo=UTC))
    with caplog.at_level(logging.INFO, logger="collector"):
        runner.run_due(runner.clock(), all_jobs=True)
        assert runner.wait_for_background(timeout=5)
    assert any("compact FAILED" in r.message for r in caplog.records)
