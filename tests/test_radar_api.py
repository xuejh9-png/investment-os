"""Radar status route: authenticated, read-only, and it must not create a ledger."""
from __future__ import annotations

from datetime import datetime

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from investment_os.api.desktop import create_app
from investment_os.research import radar_store

PATH = "/api/research/radar/status"
HEADERS = {"x-investment-os-token": "test-token"}


def test_status_requires_the_session_token(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path / "research"))
    client = TestClient(create_app(tmp_path / "nonexistent.db", "test-token"))
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers={**HEADERS, "origin": "https://evil.example"}).status_code == 403


def test_status_explains_the_schedule_even_with_no_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path / "research"))
    client = TestClient(create_app(tmp_path / "nonexistent.db", "test-token"))
    response = client.get(PATH, headers=HEADERS)
    assert response.status_code == 200
    payload = response.json()
    assert payload["schedule"]["timezone"] == "Asia/Shanghai"
    assert payload["schedule"]["hour"] == 19
    planned = datetime.fromisoformat(payload["schedule"]["next_planned_at"])
    assert planned.hour == 19 and planned.minute == 0
    assert payload["runs"] == []
    assert payload["last_auto"] is None and payload["last_manual"] is None
    assert payload["snapshot"] is None
    assert not (tmp_path / "nonexistent.db").exists()


def test_status_separates_auto_from_manual_and_reports_the_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path / "research"))
    radar_store.append_run({"run_id": "a", "trigger": "auto", "status": "SUCCESS",
                            "planned_at": "2026-11-09T19:00:00+08:00", "data_day": "2026-11-09"})
    radar_store.append_run({"run_id": "m", "trigger": "manual", "status": "SUCCESS",
                            "data_day": "2026-11-10"})
    radar_store.save_latest({"as_of": "2026-11-10", "computed_at": "2026-11-10T19:00:05+08:00",
                             "rule_version": "value-screen-2", "candidates": [{}, {}]})
    client = TestClient(create_app(tmp_path / "nonexistent.db", "test-token"))
    payload = client.get(PATH, headers=HEADERS).json()
    assert payload["last_auto"]["run_id"] == "a"
    assert payload["last_manual"]["run_id"] == "m"
    assert payload["snapshot"]["candidates"] == 2
    assert payload["snapshot"]["as_of"] == "2026-11-10"
    assert [row["run_id"] for row in payload["runs"]] == ["m", "a"]


def test_the_catch_all_symbol_route_does_not_swallow_the_status_route(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path / "research"))
    client = TestClient(create_app(tmp_path / "nonexistent.db", "test-token"))
    body = client.get(PATH, headers=HEADERS).json()
    assert "schedule" in body and "symbol" not in body
