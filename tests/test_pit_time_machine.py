"""PIT rules under test — no network, no ledger, no real data.

These tests exist because a point-in-time dataset fails silently: the report still
renders, the backtest still shows a return, and the only symptom is a number that could
not have been known on the day it is attributed to. So each rule gets an assertion:

* announcement day is not enough — the fact is usable the *next* trading day;
* a revision never rewrites history, it adds a version;
* an unknown value is NULL, never 0;
* a suspended session keeps its row with no price;
* a delisted company stays in the universe.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from investment_os.research.pit.store import (
    CONFIDENCE_CONSERVATIVE,
    CONFIDENCE_ESTIMATED,
    PitStore,
    conservative_release_date,
    next_trading_day,
)


def weekdays(start: str = "2016-01-01", end: str = "2026-12-31") -> list[str]:
    days: list[str] = []
    cursor = date.fromisoformat(start)
    stop = date.fromisoformat(end)
    while cursor <= stop:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return days


@pytest.fixture()
def store(tmp_path):
    return PitStore(tmp_path / "pit.db")


CALENDAR = weekdays()


def fact(period_end="2018-09-30", field="net_profit", value=100.0, announced_at="2018-10-29"):
    return {
        "period_end": period_end,
        "field": field,
        "value": value,
        "unit": "元",
        "announced_at": announced_at,
    }


def test_next_trading_day_is_strictly_after():
    days = ["2018-10-25", "2018-10-26", "2018-10-29"]
    assert next_trading_day(days, "2018-10-26") == "2018-10-29"
    # Nothing after the end of the calendar is "today".
    assert next_trading_day(days, "2018-10-29") is None


def test_fact_invisible_before_announcement(store):
    store.upsert_facts("sh.600519", [fact()], calendar=CALENDAR,
                       source="test", observed_at="2026-10-20T00:00:00", batch="b1")
    assert store.facts_as_of("sh.600519", "2018-10-01") == {}
    assert store.facts_as_of("sh.600519", "2018-10-29") == {}
    visible = store.facts_as_of("sh.600519", "2018-10-30")
    assert visible["net_profit"]["value"] == 100.0
    assert visible["net_profit"]["available_from"] == "2018-10-30"


def test_announcement_day_itself_is_not_usable(store):
    # Announced Friday 2018-10-26: a close-of-day signal that Friday cannot use it.
    store.upsert_facts("sh.600519", [fact(announced_at="2018-10-26")], calendar=CALENDAR,
                       source="test", observed_at="2026-10-20T00:00:00", batch="b1")
    assert store.facts_as_of("sh.600519", "2018-10-26") == {}
    assert store.facts_as_of("sh.600519", "2018-10-29")["net_profit"]["value"] == 100.0


def test_refetch_same_value_is_noop(store):
    for _ in range(2):
        counts = store.upsert_facts("sh.600519", [fact()], calendar=CALENDAR,
                                    source="test", observed_at="2026-10-20T00:00:00",
                                    batch="b1")
    assert counts["unchanged"] == 1
    history = store.fact_history("sh.600519", "2018-09-30", "net_profit")
    assert len(history) == 1


def test_revision_adds_version_without_rewriting_history(store):
    store.upsert_facts("sh.600519", [fact(value=100.0)], calendar=CALENDAR,
                       source="test", observed_at="2018-10-30T00:00:00", batch="b1")
    store.upsert_facts("sh.600519", [fact(value=130.0)], calendar=CALENDAR,
                       source="test", observed_at="2026-03-01T00:00:00", batch="b2")

    history = store.fact_history("sh.600519", "2018-09-30", "net_profit")
    assert [h["version"] for h in history] == [1, 2]
    assert history[0]["superseded_by"] == 2
    assert history[0]["value"] == 100.0  # the old number is preserved

    # A 2019 backtest must still see 100: the vendor revised it in 2026, not in 2019.
    assert store.facts_as_of("sh.600519", "2019-01-02")["net_profit"]["value"] == 100.0
    assert store.facts_as_of("sh.600519", "2026-06-01")["net_profit"]["value"] == 130.0
    assert (
        store.facts_as_of("sh.600519", "2026-06-01")["net_profit"]["date_confidence"]
        == CONFIDENCE_CONSERVATIVE
    )


def test_unknown_value_is_null_not_zero(store):
    store.upsert_facts("sh.600519", [fact(value=None)], calendar=CALENDAR,
                       source="test", observed_at="2026-10-20T00:00:00", batch="b1")
    visible = store.facts_as_of("sh.600519", "2018-12-31")
    assert visible["net_profit"]["value"] is None
    stats = store.stats()
    assert stats["facts"]["nulls"] == 1


def test_undated_fact_waits_for_the_statutory_deadline(store):
    undated = fact(value=50.0, announced_at=None)
    counts = store.upsert_facts("sh.600519", [undated], calendar=CALENDAR,
                                source="test", observed_at="2026-10-20T00:00:00", batch="b1")
    assert counts["undated"] == 1
    # Q2 (period end 2018-06-30) is due end of August; July must not see it.
    q2 = fact(period_end="2018-06-30", value=40.0, announced_at=None)
    store.upsert_facts("sh.600519", [q2], calendar=CALENDAR, source="test",
                       observed_at="2026-10-20T00:00:00", batch="b1")
    assert store.facts_as_of("sh.600519", "2018-07-01") == {}
    assert conservative_release_date("2018-06-30") == "2018-08-31"
    visible = store.facts_as_of("sh.600519", "2018-09-03")
    assert visible["net_profit"]["value"] == 40.0
    assert visible["net_profit"]["date_confidence"] == CONFIDENCE_ESTIMATED


def test_suspended_session_keeps_row_without_price(store):
    bars = [
        {"date": "2016-12-23", "close": 14.6, "volume": 1_000, "amount": 14_600,
         "tradestatus": 1, "is_st": 0},
        {"date": "2016-12-26", "close": None, "volume": None, "amount": None,
         "tradestatus": 0, "is_st": 0},
    ]
    store.upsert_bars("sh.600485", bars, "test", "2026-10-20T00:00:00")
    with store.connect() as con:
        rows = con.execute(
            "SELECT date,close,tradestatus FROM pit_bars WHERE symbol='sh.600485' ORDER BY date"
        ).fetchall()
    assert len(rows) == 2
    assert rows[1]["close"] is None
    assert rows[1]["tradestatus"] == 0


def test_delisted_security_is_kept_in_the_universe(store):
    store.upsert_securities(
        [
            {"symbol": "sh.600001", "name": "邯郸钢铁", "exchange": "sh", "board": "主板",
             "ipo_date": "1998-01-22", "out_date": "2009-12-29", "is_delisted": True},
            {"symbol": "sh.600519", "name": "贵州茅台", "exchange": "sh", "board": "主板",
             "ipo_date": "2001-08-27", "out_date": None, "is_delisted": False},
        ],
        "test",
        "2026-10-20T00:00:00",
    )
    rows = {r["symbol"]: r for r in store.load_securities()}
    assert rows["sh.600001"]["is_delisted"] == 1
    assert rows["sh.600001"]["out_date"] == "2009-12-29"
    assert store.stats()["securities"]["delisted"] == 1


def test_two_periods_pick_the_newest_available(store):
    store.upsert_facts("sh.600519", [fact(period_end="2018-06-30", value=60.0,
                                          announced_at="2018-08-02")],
                       calendar=CALENDAR, source="test",
                       observed_at="2026-10-20T00:00:00", batch="b1")
    store.upsert_facts("sh.600519", [fact(period_end="2018-09-30", value=90.0,
                                          announced_at="2018-10-29")],
                       calendar=CALENDAR, source="test",
                       observed_at="2026-10-20T00:00:00", batch="b1")
    assert store.facts_as_of("sh.600519", "2018-09-01")["net_profit"]["period_end"] == "2018-06-30"
    assert store.facts_as_of("sh.600519", "2018-11-01")["net_profit"]["period_end"] == "2018-09-30"
    assert store.facts_as_of("sh.600519", "2018-11-01")["net_profit"]["value"] == 90.0


def test_injected_future_announcement_never_leaks(store):
    """The adversarial case: a 2020 report that was only published in 2022.

    A leaky dataset shows it in a 2020 snapshot and the backtest earns money it could not
    have earned. The store must keep it invisible until the 2022 announcement.
    """
    late = fact(period_end="2020-12-31", value=999.0, announced_at="2022-04-30")
    store.upsert_facts("sh.600519", [late], calendar=CALENDAR,
                       source="test", observed_at="2026-10-20T00:00:00", batch="b1")
    assert store.facts_as_of("sh.600519", "2020-07-01") == {}
    assert store.facts_as_of("sh.600519", "2021-01-01") == {}
    assert store.facts_as_of("sh.600519", "2022-04-29") == {}
    assert store.facts_as_of("sh.600519", "2022-05-05")["net_profit"]["value"] == 999.0


def test_time_machine_detector_catches_a_planted_leak(tmp_path):
    """If a future report were forced into a past snapshot, the audit must say so.

    The store cannot create that state through its own API, so the row is written with raw
    SQL: this tests the *detector*, which is the only thing standing between a bad loader
    and a confident-looking backtest.
    """
    from investment_os.research.pit.audit import _time_machine

    db = tmp_path / "pit.db"
    pit = PitStore(db)
    with pit.connect() as con:
        con.execute(
            """INSERT INTO pit_facts
                 (symbol,period_end,field,value,unit,announced_at,available_from,
                  date_confidence,version,superseded_by,observed_at,source,batch)
               VALUES('sh.600519','2020-12-31','net_profit',1.0,'元','2022-04-30',
                      '2020-07-01','exact',1,NULL,'2026-10-20','test','b1')"""
        )
    report = _time_machine(pit, ["sh.600519"])
    hits = sum(v["leak_count"] for v in report.values())
    assert hits >= 1, "the detector must flag a fact available before its announcement"
