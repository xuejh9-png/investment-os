"""L-18 回归：收盘日线刷新只写「今天、真实、有价」的收盘价。

这个模块会写正式账本，所以每条护栏都要有一把锁：
* 15:10 之前 / 周末不跑；
* 行情日期不是今天（节假日、停牌、源没翻页）一律跳过，不能把旧收盘价倒填成今天；
* 演示源一律拒绝；
* 同一天重复跑是幂等的。
"""

from __future__ import annotations

import threading
import time
from datetime import datetime

import pytest

from investment_os.data.daily_close import (
    CLOSE_READY,
    JOB_NAME,
    refresh_daily_closes,
    refresh_ready,
    start_daily_refresh,
)
from investment_os.data.intraday import CN_TZ

SYMBOLS = ("600519", "159567")


class _FakeService:
    def __init__(self, quotes, errors=None):
        self._quotes = quotes
        self._errors = errors or []
        self.calls: list[tuple[list[str], bool]] = []

    def snapshot(self, symbols, *, force=False):
        self.calls.append((list(symbols), force))
        return {"quotes": self._quotes, "errors": self._errors}


def _quote(symbol: str, price: float, *, when: str, source: str = "腾讯财经", previous=1.0):
    return {
        "symbol": symbol,
        "price": price,
        "previous_close": previous,
        "quote_time": when,
        "source": source,
        "source_url": f"https://gu.qq.com/{symbol}",
    }


@pytest.fixture
def watchlist(repo):
    for symbol in SYMBOLS:
        repo.add_watchlist(symbol, symbol)
    return repo


def _at(day: str, hour: int, minute: int) -> datetime:
    return datetime.fromisoformat(f"{day}T{hour:02d}:{minute:02d}:00").replace(tzinfo=CN_TZ)


# ------------------------------------------------------------------ 时间门槛

def test_ready_before_close_is_false_and_has_a_reason():
    ready, reason = refresh_ready(_at("2026-10-19", 14, 0))
    assert ready is False
    assert "收盘" in reason


def test_ready_on_weekend_is_false():
    ready, reason = refresh_ready(_at("2026-10-17", 16, 0))  # Saturday
    assert ready is False
    assert "周末" in reason


def test_ready_after_close_on_a_weekday_is_true():
    assert refresh_ready(_at("2026-10-19", CLOSE_READY.hour, CLOSE_READY.minute))[0] is True


def test_before_close_writes_nothing(watchlist):
    service = _FakeService([_quote("600519", 1337.0, when="2026-10-19T14:00:00+08:00")])
    result = refresh_daily_closes(watchlist, service=service, now=_at("2026-10-19", 14, 0))

    assert result["status"] == "skipped"
    assert watchlist.query("SELECT * FROM quotes_daily") == []
    assert watchlist.query("SELECT * FROM job_runs") == []
    assert service.calls == []  # 连网络都不碰


# ------------------------------------------------------------------ 正常写入

def test_after_close_writes_real_closes_and_a_job_run(watchlist):
    service = _FakeService(
        [
            _quote("600519", 1337.37, when="2026-10-19T15:00:00+08:00"),
            _quote("159567", 0.661, when="2026-10-19T15:00:00+08:00"),
        ]
    )
    result = refresh_daily_closes(watchlist, service=service, now=_at("2026-10-19", 15, 30))

    assert result["status"] == "success"
    assert result["written"] == 2
    rows = {row["symbol"]: row for row in watchlist.query("SELECT * FROM quotes_daily")}
    assert rows["600519"]["close"] == pytest.approx(1337.37)
    assert rows["600519"]["data_date"] == "2026-10-19"
    assert rows["600519"]["source"].endswith("/收盘")
    assert rows["600519"]["validation_status"] == "validated"

    jobs = watchlist.query("SELECT * FROM job_runs")
    assert len(jobs) == 1
    assert jobs[0]["job_name"] == JOB_NAME
    assert jobs[0]["status"] == "success"
    assert jobs[0]["data_date"] == "2026-10-19"


def test_second_run_on_the_same_day_is_idempotent(watchlist):
    quotes = [_quote("600519", 1337.37, when="2026-10-19T15:00:00+08:00")]
    refresh_daily_closes(watchlist, service=_FakeService(quotes), now=_at("2026-10-19", 15, 30))
    second = refresh_daily_closes(
        watchlist, service=_FakeService(quotes), now=_at("2026-10-19", 15, 40)
    )

    assert second["written"] == 0
    assert second["unchanged"] == 1
    assert len(watchlist.query("SELECT * FROM quotes_daily")) == 1


# ------------------------------------------------------- 拒绝「不是今天」的行情

def test_a_holiday_quote_from_an_older_session_is_not_backfilled(watchlist):
    service = _FakeService([_quote("600519", 1263.0, when="2026-10-08T15:00:00+08:00")])
    result = refresh_daily_closes(watchlist, service=service, now=_at("2026-10-19", 15, 30))

    assert result["written"] == 0
    assert any("不是今天" in item for item in result["skipped"])
    assert watchlist.query("SELECT * FROM quotes_daily") == []
    # 仍然留下一条任务记录：跳过也是一次真实的尝试。
    assert watchlist.query("SELECT * FROM job_runs")[0]["status"] == "partial"


def test_force_still_refuses_a_stale_date(watchlist):
    service = _FakeService([_quote("600519", 1263.0, when="2026-10-16T15:00:00+08:00")])
    result = refresh_daily_closes(
        watchlist, service=service, now=_at("2026-10-19", 10, 0), force=True
    )
    assert result["written"] == 0


def test_force_never_turns_an_intraday_print_into_a_close(watchlist):
    """`force` 只跳过本机时钟门槛，不能把 14:07 的盘中价记成收盘价。"""
    service = _FakeService([_quote("600519", 1337.0, when="2026-10-19T14:07:00+08:00")])
    result = refresh_daily_closes(
        watchlist, service=service, now=_at("2026-10-19", 14, 10), force=True
    )
    assert result["written"] == 0
    assert any("还没收盘" in item for item in result["skipped"])


def test_demo_source_is_never_written(watchlist):
    service = _FakeService(
        [
            _quote("600519", 1550.0, when="2026-10-19T15:00:00+08:00", source="offline_demo_fixture"),
            _quote("159567", 0.661, when="2026-10-19T15:00:00+08:00"),
        ]
    )
    result = refresh_daily_closes(watchlist, service=service, now=_at("2026-10-19", 15, 30))

    rows = {row["symbol"]: row for row in watchlist.query("SELECT * FROM quotes_daily")}
    assert "600519" not in rows
    assert rows["159567"]["close"] == pytest.approx(0.661)
    assert result["status"] == "partial"


def test_provider_failure_is_reported_and_writes_nothing(watchlist):
    service = _FakeService([], errors=[{"provider": "腾讯财经", "reason": "网络连接失败"}])
    result = refresh_daily_closes(watchlist, service=service, now=_at("2026-10-19", 15, 30))

    assert result["status"] == "failed"
    assert result["written"] == 0
    assert "网络连接失败" in result["message"]


# ------------------------------------------------------------ 线程调度真的会触发

def test_background_thread_fires_once_and_then_stops(watchlist):
    """调度器不是摆设：时钟到 15:10 之后，它必须自己写一次，且当天不重复写。"""
    service = _FakeService([_quote("600519", 1337.37, when="2026-10-19T15:00:00+08:00")])
    stop = threading.Event()
    thread = start_daily_refresh(
        watchlist,
        service=service,
        clock=lambda: _at("2026-10-19", 15, 30),
        interval_seconds=0.05,
        initial_delay_seconds=0.01,
        stop=stop,
    )
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if watchlist.query("SELECT * FROM job_runs"):
            break
        time.sleep(0.02)
    stop.set()
    thread.join(timeout=2)

    jobs = watchlist.query("SELECT * FROM job_runs")
    assert len(jobs) == 1
    assert len(service.calls) == 1
    assert watchlist.query("SELECT * FROM quotes_daily")[0]["close"] == pytest.approx(1337.37)


def test_background_thread_does_nothing_before_close(watchlist):
    service = _FakeService([_quote("600519", 1337.0, when="2026-10-19T14:00:00+08:00")])
    stop = threading.Event()
    thread = start_daily_refresh(
        watchlist,
        service=service,
        clock=lambda: _at("2026-10-19", 14, 0),
        interval_seconds=0.05,
        initial_delay_seconds=0.01,
        stop=stop,
    )
    time.sleep(0.3)
    stop.set()
    thread.join(timeout=2)

    assert service.calls == []
    assert watchlist.query("SELECT * FROM quotes_daily") == []
