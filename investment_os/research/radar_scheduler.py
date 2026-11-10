"""The 19:00 Asia/Shanghai radar slot and its catch-up arithmetic.

Scope
-----
This runs *inside* the desktop bridge process, next to the existing guarded daily-close
refresh. It is deliberately not a launchd agent: registering a system-level task is a
separate capability that needs its own approval (``AGENTS.md`` §9). A thread that exists
only while the app is open cannot outlive the user's intent.

What it guarantees, and what it does not
----------------------------------------
* At 19:00 on a weekday, if the bridge is running, the scan fires without the user
  pressing anything. That is the approved product requirement.
* If the Mac was asleep, shut down, or offline at 19:00, the slot is *missed*. On the next
  tick after wake/launch the scan runs as ``catchup`` and the run record keeps both the
  planned time and the real execution time. Nothing is reported as on-time when it was not.
* Weekends have no slot. A public holiday has a slot but the provider still returns the
  previous session's data, so the run succeeds with ``no_new_data`` instead of inventing a
  new signal — the data day, not the calendar, decides whether the answer changed.

All times are computed in ``Asia/Shanghai``, which has no DST, so a naive ``replace()`` on
an aware datetime is safe here. Do not copy that shortcut into a DST timezone.
"""

from __future__ import annotations

import os
import threading
from datetime import date, datetime, time, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

from investment_os.research import radar_store

CN = ZoneInfo("Asia/Shanghai")

RADAR_HOUR = 19
RADAR_MINUTE = 0
#: Firing within this window after 19:00 still counts as an on-time ``auto`` run.
ON_TIME_GRACE = timedelta(minutes=10)
#: Do not hammer a failing provider: at most one retry per plan per this interval.
RETRY_INTERVAL = timedelta(minutes=15)
MAX_ATTEMPTS_PER_PLAN = 3


def auto_enabled() -> bool:
    return os.environ.get("INVESTMENT_OS_RADAR_AUTO", "1") != "0"


def plan_on(day: date) -> datetime:
    return datetime.combine(day, time(RADAR_HOUR, RADAR_MINUTE), tzinfo=CN)


def _is_slot_day(day: date) -> bool:
    return day.weekday() < 5


def last_due_plan(now: datetime) -> datetime:
    """Most recent weekday 19:00 at or before ``now`` (never in the future)."""
    local = now.astimezone(CN)
    day = local.date()
    candidate = plan_on(day)
    if candidate > local:
        day -= timedelta(days=1)
        candidate = plan_on(day)
    while not _is_slot_day(candidate.date()):
        candidate -= timedelta(days=1)
    return candidate


def next_plan(now: datetime) -> datetime:
    """Next weekday 19:00 strictly after ``now`` — what the UI shows as 下次计划."""
    local = now.astimezone(CN)
    candidate = plan_on(local.date())
    if candidate <= local:
        candidate += timedelta(days=1)
    while not _is_slot_day(candidate.date()):
        candidate += timedelta(days=1)
    return candidate


def classify(now: datetime, planned_at: datetime) -> str:
    """``auto`` when on time, ``catchup`` when the slot was already missed."""
    delta = now.astimezone(CN) - planned_at.astimezone(CN)
    return "auto" if timedelta(0) <= delta <= ON_TIME_GRACE else "catchup"


class RadarScheduler:
    """One guarded worker. ``tick`` is pure enough to unit-test with a frozen clock."""

    def __init__(
        self,
        scan: Callable[..., dict[str, Any]],
        *,
        clock: Callable[[], datetime] | None = None,
        interval_seconds: float = 60.0,
        initial_delay_seconds: float = 45.0,
        stop: threading.Event | None = None,
    ) -> None:
        self.scan = scan
        self.clock = clock or (lambda: datetime.now(CN))
        self.interval = interval_seconds
        self.initial_delay = initial_delay_seconds
        self.stop = stop or threading.Event()
        self._handled: set[str] = set()
        self._attempts: dict[str, int] = {}
        self._last_try: dict[str, datetime] = {}
        self.state: dict[str, Any] = {
            "running": False,
            "last_tick_at": None,
            "last_trigger": None,
            "last_planned_at": None,
            "last_result": None,
            "error": None,
        }

    # ------------------------------------------------------------------ decisions

    def due_slot(self, now: datetime | None = None) -> dict[str, Any]:
        """Read-only view of whether a slot is owed. Used by the status endpoint."""
        local = (now or self.clock()).astimezone(CN)
        due = last_due_plan(local)
        key = due.isoformat(timespec="seconds")
        last = radar_store.last_run(kinds=radar_store.SCHEDULED_TRIGGERS)
        satisfied = bool(
            last
            and last.get("planned_at") == key
            and last.get("status") == "SUCCESS"
        )
        return {
            "planned_at": key,
            "satisfied": satisfied,
            "pending_catchup": (not satisfied) and (local - due) > ON_TIME_GRACE,
            "last_scheduled_run": last,
        }

    def tick(self, now: datetime | None = None) -> dict[str, Any] | None:
        """Run the owed slot once, if any. Returns the run record or ``None``."""
        if not auto_enabled():
            return None
        local = (now or self.clock()).astimezone(CN)
        due = last_due_plan(local)
        key = due.isoformat(timespec="seconds")
        if key in self._handled:
            return None

        last = radar_store.last_run(kinds=radar_store.SCHEDULED_TRIGGERS)
        if last and last.get("planned_at") == key and last.get("status") == "SUCCESS":
            self._handled.add(key)
            return None

        if self._attempts.get(key, 0) >= MAX_ATTEMPTS_PER_PLAN:
            self._handled.add(key)
            return None
        previous_try = self._last_try.get(key)
        if previous_try is not None and (local - previous_try) < RETRY_INTERVAL:
            return None

        trigger = classify(local, due)
        self._attempts[key] = self._attempts.get(key, 0) + 1
        self._last_try[key] = local
        self.state.update(
            last_tick_at=local.isoformat(timespec="seconds"),
            last_trigger=trigger,
            last_planned_at=key,
        )
        try:
            run = self.scan(trigger=trigger, planned_at=key)
        except Exception as exc:  # noqa: BLE001 - a failed scan must never kill the bridge
            run = {
                "trigger": trigger,
                "planned_at": key,
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }
        self.state["last_result"] = run.get("status") if isinstance(run, dict) else None
        if isinstance(run, dict) and run.get("status") == "SUCCESS":
            self._handled.add(key)
            self.state["error"] = None
        elif isinstance(run, dict) and run.get("status") == "BUSY":
            # Someone (the user) is already scanning; not a failed attempt.
            self._attempts[key] = max(0, self._attempts.get(key, 1) - 1)
        elif isinstance(run, dict):
            self.state["error"] = run.get("error") or run.get("reason")
        return run

    # --------------------------------------------------------------------- thread

    def start(self) -> threading.Thread:
        def loop() -> None:
            if self.stop.wait(self.initial_delay):
                return
            self.state["running"] = True
            while not self.stop.is_set():
                try:
                    self.tick()
                except Exception:  # noqa: BLE001 - keep the loop alive and observable
                    pass
                self.stop.wait(self.interval)
            self.state["running"] = False

        thread = threading.Thread(target=loop, name="radar-scheduler", daemon=True)
        thread.start()
        return thread


_SCHEDULER: RadarScheduler | None = None
_SCHEDULER_LOCK = threading.Lock()


def start_radar_scheduler(**kwargs: Any) -> RadarScheduler:
    """Idempotent: one scheduler per process, however many times startup runs."""
    global _SCHEDULER
    with _SCHEDULER_LOCK:
        if _SCHEDULER is not None:
            return _SCHEDULER
        from investment_os.research import scanner

        scheduler = RadarScheduler(scanner.execute_scan, **kwargs)
        scheduler.start()
        _SCHEDULER = scheduler
        return scheduler


def describe(now: datetime | None = None) -> dict[str, Any]:
    """Everything the UI needs to explain the schedule, computed without side effects."""
    local = (now or datetime.now(CN)).astimezone(CN)
    slot = _SCHEDULER.due_slot(local) if _SCHEDULER is not None else _due_slot_standalone(local)
    return {
        "timezone": "Asia/Shanghai",
        "hour": RADAR_HOUR,
        "minute": RADAR_MINUTE,
        "next_planned_at": next_plan(local).isoformat(timespec="seconds"),
        "last_due_plan": slot["planned_at"],
        "pending_catchup": slot["pending_catchup"],
        "auto_enabled": auto_enabled(),
        "in_process": True,
        "thread_running": bool(_SCHEDULER.state.get("running")) if _SCHEDULER else False,
        "last_tick_at": _SCHEDULER.state.get("last_tick_at") if _SCHEDULER else None,
        "note": (
            "19:00 自动扫描由 App 自身进程执行；关闭窗口即停止，重新打开后补扫错过的时段。"
            "系统级常驻（关机也准点）需另行批准安装 launchd 任务。"
        ),
    }


def _due_slot_standalone(local: datetime) -> dict[str, Any]:
    due = last_due_plan(local)
    key = due.isoformat(timespec="seconds")
    last = radar_store.last_run(kinds=radar_store.SCHEDULED_TRIGGERS)
    satisfied = bool(last and last.get("planned_at") == key and last.get("status") == "SUCCESS")
    return {
        "planned_at": key,
        "satisfied": satisfied,
        "pending_catchup": (not satisfied) and (local - due) > ON_TIME_GRACE,
        "last_scheduled_run": last,
    }
