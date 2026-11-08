"""桥接层：/api/research/company/{symbol} 的鉴权、参数校验与报价合并。"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import investment_os.api.desktop as desktop  # noqa: E402
import investment_os.research.pit.panel as panel_module  # noqa: E402
from investment_os.research.pit.store import PitStore  # noqa: E402

TOKEN = "test-token"


class _QuoteService:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[list[str]] = []

    def snapshot(self, symbols, *, force=False):
        self.calls.append(list(symbols))
        if self.fail:
            raise RuntimeError("provider down")
        return {
            "fetched_at": "2026-11-05T13:20:00+08:00",
            "market_state_label": "交易中",
            "quotes": [
                {
                    "symbol": "600519",
                    "name": "贵州茅台",
                    "price": 1445.6,
                    "source": "腾讯财经",
                    "quote_time": "2026-11-05T13:20:01+08:00",
                    "is_stale": False,
                }
            ],
            "errors": [],
        }


@pytest.fixture()
def pit_db(tmp_path):
    path = tmp_path / "pit.db"
    store = PitStore(path)
    store.upsert_securities(
        [{
            "symbol": "sh.600519", "name": "贵州茅台", "exchange": "sh", "board": "主板",
            "ipo_date": "2001-08-27", "out_date": None, "is_delisted": False,
        }],
        source="test",
        fetched_at="2026-11-05T00:00:00",
    )
    days = [f"2026-04-{d:02d}" for d in range(1, 21)]
    store.upsert_facts(
        "sh.600519",
        [
            {"period_end": "2025-12-31", "field": "net_profit", "value": 1.0e10,
             "unit": "元", "announced_at": "2026-04-17"},
            {"period_end": "2025-12-31", "field": "eps_ttm", "value": 8.0,
             "unit": "元/股", "announced_at": "2026-04-17"},
            {"period_end": "2025-12-31", "field": "total_share", "value": 1.0e9,
             "unit": "股", "announced_at": "2026-04-17"},
        ],
        calendar=days,
        source="test",
        observed_at="2026-11-05T00:00:00",
        batch="test",
    )
    return path


def _client(tmp_path, monkeypatch, pit_db, service):
    monkeypatch.setattr(panel_module, "pit_db_path", lambda: pit_db)
    monkeypatch.setattr(desktop, "_QUOTE_SERVICE", service)
    app = desktop.create_app(tmp_path / "bridge.db", TOKEN)
    return TestClient(app)


def test_company_panel_requires_token(tmp_path, monkeypatch, pit_db):
    client = _client(tmp_path, monkeypatch, pit_db, _QuoteService())
    assert client.get("/api/research/company/600519").status_code == 401


def test_company_panel_rejects_non_six_digit_symbol(tmp_path, monkeypatch, pit_db):
    client = _client(tmp_path, monkeypatch, pit_db, _QuoteService())
    response = client.get(
        "/api/research/company/60051a", headers={"x-investment-os-token": TOKEN}
    )
    assert response.status_code == 400
    assert "六位" in response.json()["error"]


def test_company_panel_merges_reference_price(tmp_path, monkeypatch, pit_db):
    service = _QuoteService()
    client = _client(tmp_path, monkeypatch, pit_db, service)
    response = client.get(
        "/api/research/company/600519", headers={"x-investment-os-token": TOKEN}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["coverage"] == "COVERED"
    assert payload["price"]["value"] == pytest.approx(1445.6)
    assert payload["price"]["source"] == "腾讯财经"
    assert "不进入正式估值" in payload["price"]["notice"]
    assert service.calls == [["600519"]]


def test_quote_failure_does_not_hide_the_facts(tmp_path, monkeypatch, pit_db):
    client = _client(tmp_path, monkeypatch, pit_db, _QuoteService(fail=True))
    payload = client.get(
        "/api/research/company/600519", headers={"x-investment-os-token": TOKEN}
    ).json()
    assert payload["coverage"] == "COVERED"
    assert payload["price"]["value"] is None
    assert "报价服务不可用" in payload["price"]["reason"]


def test_uncovered_candidate_does_not_wait_for_unused_quote(tmp_path, monkeypatch, pit_db):
    service = _QuoteService()
    client = _client(tmp_path, monkeypatch, pit_db, service)
    response = client.get("/api/research/company/600100", headers={"x-investment-os-token": TOKEN})
    assert response.status_code == 200
    assert response.json()["coverage"] == "UNCOVERED"
    assert response.json()["price"]["value"] is None
    assert service.calls == []
