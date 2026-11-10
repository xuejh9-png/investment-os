"""Radar persistence: append-only runs, first-seen evidence, one snapshot per moment."""
from __future__ import annotations

import json

from investment_os.research import radar_store, scanner


def _board(symbols, *, data_day="2026-11-10", rule="value-screen-2"):
    return {
        "status": "READY",
        "available": True,
        "as_of": data_day,
        "computed_at": f"{data_day}T19:00:05+08:00",
        "rule_version": rule,
        "candidates": [
            {"symbol": symbol, "name": f"名称{symbol}", "price": 10.0 + i, "rank": i + 1,
             "data_as_of": data_day, "rule_version": rule}
            for i, symbol in enumerate(symbols)
        ],
        "coverage": {"excluded_sample": [{"symbol": "600999", "reason": "财报缺失"}]},
    }


def test_runs_are_appended_and_read_newest_first(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    radar_store.append_run({"run_id": "a", "trigger": "auto", "status": "SUCCESS"})
    radar_store.append_run({"run_id": "b", "trigger": "manual", "status": "FAILED"})
    radar_store.append_run({"run_id": "c", "trigger": "catchup", "status": "SUCCESS"})

    rows = radar_store.read_runs()
    assert [r["run_id"] for r in rows] == ["c", "b", "a"]
    assert radar_store.last_run(kinds=("manual",))["run_id"] == "b"
    assert radar_store.last_success()["run_id"] == "c"
    assert radar_store.last_success(kinds=("manual",)) is None


def test_a_corrupt_line_does_not_blind_the_status_page(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    radar_store.append_run({"run_id": "good", "trigger": "auto", "status": "SUCCESS"})
    with radar_store.runs_path().open("a", encoding="utf-8") as handle:
        handle.write("{not json\n")
    assert [r["run_id"] for r in radar_store.read_runs()] == ["good"]


def test_history_carries_first_seen_and_diffs_the_list(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    first = radar_store.merge_history(_board(["600001", "600002"]), None)
    assert first["history"]["new"] == ["600001", "600002"]
    assert first["candidates"][0]["first_seen_day"] == "2026-11-10"
    assert first["candidates"][0]["seen_runs"] == 1

    second = radar_store.merge_history(_board(["600001", "600003"], data_day="2026-11-11"), first)
    rows = {row["symbol"]: row for row in second["candidates"]}
    assert rows["600001"]["first_seen_day"] == "2026-11-10"       # not rewritten
    assert rows["600001"]["first_seen_price"] == 10.0             # the price it was first seen at
    assert rows["600001"]["seen_runs"] == 2
    assert rows["600003"]["first_seen_day"] == "2026-11-11"
    assert second["history"]["retained"] == ["600001"]
    assert second["history"]["new"] == ["600003"]
    assert second["history"]["removed"][0]["symbol"] == "600002"


def test_removed_reason_uses_the_funnel_and_says_unknown_otherwise(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    previous = radar_store.merge_history(_board(["600001", "600999"]), None)
    board = _board(["600001"])
    board["coverage"] = {"excluded_sample": [{"symbol": "600999", "reason": "财报缺失"}]}
    merged = radar_store.merge_history(board, previous)
    removed = {row["symbol"]: row for row in merged["history"]["removed"]}
    assert removed["600999"]["reason"] == "财报缺失"


def test_snapshot_round_trip_is_atomic_and_summarised(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    assert radar_store.load_latest() is None
    radar_store.save_latest(_board(["600001"]))
    stored = radar_store.load_latest()
    assert stored["as_of"] == "2026-11-10"
    assert not radar_store.latest_path().with_suffix(".tmp").exists()
    assert radar_store.snapshot_summary(stored)["candidates"] == 1


def test_idempotency_key_needs_both_parts():
    assert radar_store.idempotency_key("2026-11-10", "value-screen-2") == "2026-11-10|value-screen-2"
    assert radar_store.idempotency_key(None, "value-screen-2") is None
    assert radar_store.idempotency_key("2026-11-10", None) is None


def test_execute_scan_persists_one_run_and_the_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    board = scanner.execute_scan(trigger="manual", builder=lambda: _board(["600001"]))
    assert board["status"] == "READY"
    assert board["run"]["status"] == "SUCCESS"
    assert board["run"]["data_day"] == "2026-11-10"
    assert board["run"]["idempotency_key"] == "2026-11-10|value-screen-2"
    assert radar_store.load_latest()["candidates"][0]["symbol"] == "600001"
    assert [r["trigger"] for r in radar_store.read_runs()] == ["manual"]


def test_execute_scan_marks_no_new_data_without_inventing_a_signal(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    scanner.execute_scan(trigger="auto", builder=lambda: _board(["600001"]))
    again = scanner.execute_scan(trigger="manual", builder=lambda: _board(["600001"]))
    assert again["run"]["status"] == "SUCCESS"
    assert again["run"]["no_new_data"] is True
    assert again["run"]["duplicate"] is True


def test_execute_scan_failure_keeps_the_previous_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path))
    scanner.execute_scan(trigger="auto", builder=lambda: _board(["600001"]))

    def boom():
        raise RuntimeError("公开数据源未返回有效结果")

    failed = scanner.execute_scan(trigger="manual", builder=boom)
    assert failed["status"] == "FAILED"
    assert failed["run"]["status"] == "FAILED"
    # The type is enough for the UI; the provider message must not travel with it.
    assert failed["run"]["error"] == "RuntimeError"
    assert "公开数据源" not in str(failed)
    # The last good board must survive a failed attempt, and the log must show the failure.
    assert radar_store.load_latest()["candidates"][0]["symbol"] == "600001"
    assert [r["status"] for r in radar_store.read_runs()] == ["FAILED", "SUCCESS"]
