"""19:00 slot arithmetic and catch-up behaviour, with a frozen clock."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from investment_os.research import radar_scheduler, radar_store

CN = ZoneInfo("Asia/Shanghai")


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=CN)


def test_next_plan_is_the_following_weekday_1900():
    assert radar_scheduler.next_plan(at("2026-11-10T16:54:00")) == at("2026-11-10T19:00:00")
    assert radar_scheduler.next_plan(at("2026-11-10T19:00:01")) == at("2026-11-11T19:00:00")
    # Friday after the slot rolls to Monday: weekends have no slot.
    assert radar_scheduler.next_plan(at("2026-11-13T20:00:00")) == at("2026-11-16T19:00:00")


def test_last_due_plan_falls_back_over_the_weekend():
    assert radar_scheduler.last_due_plan(at("2026-11-10T16:54:00")) == at("2026-11-09T19:00:00")
    assert radar_scheduler.last_due_plan(at("2026-11-10T19:05:00")) == at("2026-11-10T19:00:00")
    assert radar_scheduler.last_due_plan(at("2026-11-14T12:00:00")) == at("2026-11-13T19:00:00")
    assert radar_scheduler.last_due_plan(at("2026-11-16T09:00:00")) == at("2026-11-13T19:00:00")


def test_on_time_and_late_are_labelled_differently():
    assert radar_scheduler.classify(at("2026-11-10T19:05:00"), at("2026-11-10T19:00:00")) == "auto"
    assert radar_scheduler.classify(at("2026-11-10T20:30:00"), at("2026-11-10T19:00:00")) == "catchup"
    assert radar_scheduler.classify(at("2026-11-11T09:00:00"), at("2026-11-10T19:00:00")) == "catchup"


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    monkeypatch.delenv("INVESTMENT_OS_RADAR_AUTO", raising=False)
    return tmp_path


def _scheduler(calls, **kwargs):
    def scan(*, trigger, planned_at=None):
        calls.append({"trigger": trigger, "planned_at": planned_at})
        return {"status": "SUCCESS", "trigger": trigger, "planned_at": planned_at}

    return radar_scheduler.RadarScheduler(scan, **kwargs)


def test_tick_fires_once_per_slot(isolated):
    calls: list[dict] = []
    scheduler = _scheduler(calls)
    assert scheduler.tick(at("2026-11-10T19:01:00"))["status"] == "SUCCESS"
    assert scheduler.tick(at("2026-11-10T19:02:00")) is None
    assert calls == [{"trigger": "auto", "planned_at": "2026-11-10T19:00:00+08:00"}]


def test_tick_records_the_planned_slot_when_the_run_was_missed(isolated):
    calls: list[dict] = []
    scheduler = _scheduler(calls)
    scheduler.tick(at("2026-11-10T21:40:00"))
    assert calls == [{"trigger": "catchup", "planned_at": "2026-11-10T19:00:00+08:00"}]


def test_a_successful_slot_is_not_repeated_after_a_restart(isolated):
    radar_store.append_run({
        "run_id": "x", "trigger": "auto", "status": "SUCCESS",
        "planned_at": "2026-11-10T19:00:00+08:00", "data_day": "2026-11-10",
    })
    calls: list[dict] = []
    scheduler = _scheduler(calls)
    assert scheduler.tick(at("2026-11-10T21:00:00")) is None
    assert calls == []


def test_a_failed_slot_is_retried_but_not_in_a_tight_loop(isolated):
    def boom(**kwargs):
        raise RuntimeError("断网")

    scheduler = radar_scheduler.RadarScheduler(boom)
    first = scheduler.tick(at("2026-11-10T19:01:00"))
    assert first["status"] == "FAILED"
    assert scheduler.tick(at("2026-11-10T19:02:00")) is None       # inside RETRY_INTERVAL
    second = scheduler.tick(at("2026-11-10T19:20:00"))
    assert second["status"] == "FAILED"
    assert first["planned_at"] == "2026-11-10T19:00:00+08:00"


def test_retries_stop_after_the_attempt_budget(isolated):
    calls: list[dict] = []

    def boom(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("断网")

    scheduler = radar_scheduler.RadarScheduler(boom)
    base = at("2026-11-10T19:00:00")
    for step in (1, 2, 3, 4, 5, 6):
        scheduler.tick(base + timedelta(minutes=20 * step))
    assert len(calls) == radar_scheduler.MAX_ATTEMPTS_PER_PLAN


def test_auto_switch_off_means_no_background_scan(isolated, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RADAR_AUTO", "0")
    calls: list[dict] = []
    scheduler = _scheduler(calls)
    assert scheduler.tick(at("2026-11-10T19:01:00")) is None
    assert calls == []


def test_due_slot_reports_a_pending_catchup_without_scanning(isolated):
    slot = radar_scheduler._due_slot_standalone(at("2026-11-10T21:00:00"))
    assert slot["planned_at"] == "2026-11-10T19:00:00+08:00"
    assert slot["pending_catchup"] is True
    assert slot["satisfied"] is False
