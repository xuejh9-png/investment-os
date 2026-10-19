"""桥接层：/api/quotes 鉴权、参数校验与 L-23 刷新文案。

这些断言依赖 FastAPI/httpx，主 Streamlit 环境刻意不装；用 importorskip 保护。
桌面环境的真实运行方式是 `./.venv-desktop/bin/python -m pytest`。
"""

from __future__ import annotations

from datetime import timedelta

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import investment_os.api.desktop as desktop  # noqa: E402

TOKEN = "test-token"


class _FakeQuoteService:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], bool]] = []

    def snapshot(self, symbols, *, force=False):
        self.calls.append((list(symbols), force))
        return {
            "fetched_at": "2026-10-19T11:46:00+08:00",
            "market_state": "lunch",
            "market_state_label": "午间休市",
            "poll_after_seconds": 300,
            "quotes": [
                {
                    "symbol": "600519",
                    "name": "贵州茅台",
                    "asset_type": "stock",
                    "price": 1337.37,
                    "change_pct": 0.0063,
                    "is_stale": False,
                    "source": "腾讯财经",
                }
            ],
            "errors": [],
            "providers": ["腾讯财经"],
            "is_demo": False,
            "notice": "盘中参考价，不进入正式估值；收盘价与估值仍以账本为准。",
        }


def _client(tmp_path, monkeypatch):
    service = _FakeQuoteService()
    monkeypatch.setattr(desktop, "_QUOTE_SERVICE", service)
    app = desktop.create_app(tmp_path / "bridge.db", TOKEN)
    return TestClient(app), service


def test_quotes_requires_token(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch)
    response = client.get("/api/quotes?symbols=600519")
    assert response.status_code == 401


def test_quotes_requires_symbols(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch)
    response = client.get("/api/quotes", headers={"x-investment-os-token": TOKEN})
    assert response.status_code == 400
    assert "symbols" in response.json()["error"]


def test_quotes_returns_display_only_payload_and_forwards_force(tmp_path, monkeypatch):
    client, service = _client(tmp_path, monkeypatch)
    response = client.get(
        "/api/quotes?symbols=600519,159567&force=true",
        headers={"x-investment-os-token": TOKEN},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_demo"] is False
    assert payload["quotes"][0]["price"] == pytest.approx(1337.37)
    assert payload["notice"]
    assert service.calls == [(["600519", "159567"], True)]


class _JobRepo:
    def __init__(self, rows):
        self.rows = rows

    def list_job_runs(self, limit: int = 200):
        return self.rows


def _job_row(data_date: str | None) -> dict:
    return {
        "job_name": "refresh_quotes",
        "provider": "AKShare multi-source",
        "status": "success",
        "data_date": data_date,
        "finished_at": "2026-10-09T09:09:12+00:00",
        "message": "完成",
    }


def test_historical_success_is_not_worded_as_current():
    old = (desktop._cn_today() - timedelta(days=10)).isoformat()
    jobs = desktop._jobs(_JobRepo([_job_row(old)]))
    detail = jobs[0]["detail"]
    assert "已过期" in detail
    assert old in detail
    assert "全部标的已取到最新行情" not in detail


def test_today_success_keeps_the_plain_wording():
    jobs = desktop._jobs(_JobRepo([_job_row(desktop._cn_today().isoformat())]))
    assert jobs[0]["detail"] == "全部标的已取到最新行情。"


def test_success_without_a_data_date_does_not_claim_latest():
    jobs = desktop._jobs(_JobRepo([_job_row(None)]))
    assert "没有记录报价日期" in jobs[0]["detail"]


# ------------------------------------------------------------ L-20 回归（日期口径）

def _quote_row(symbol: str, close: float, source: str, data_date: str, fetched_at: str) -> dict:
    return {
        "symbol": symbol,
        "market": "CN",
        "data_date": data_date,
        "close": close,
        "previous_close": None,
        "currency": "CNY",
        "source": source,
        "source_url": None,
        "fetched_at": fetched_at,
        "validation_status": "validated",
    }


def test_demo_row_on_a_newer_date_does_not_delete_the_real_quote(repo):
    """L-20：先取 MAX(data_date) 再过滤，会把整只标的丢掉。

    正式库里一旦出现「最新日期只有演示价」的情况（离线回退就会这样写），
    旧实现返回空，持仓退回截图基线；正确实现必须回退到最近一条真实报价。
    """
    repo.upsert_quote(
        _quote_row("600519", 1263.0, "AKShare/Eastmoney A-share", "2026-10-09", "2026-10-09T09:10:00Z")
    )
    repo.upsert_quote(
        _quote_row("600519", 1550.0, "offline_demo_fixture", "2026-10-20", "2026-10-20T09:10:00Z")
    )

    quotes = desktop.verified_quotes(repo)
    assert quotes["600519"]["close"] == pytest.approx(1263.0)
    assert quotes["600519"]["data_date"] == "2026-10-09"
    assert quotes["600519"]["source"] == "AKShare/Eastmoney A-share"


def test_symbol_with_only_demo_rows_is_still_unvalued(repo):
    repo.upsert_quote(
        _quote_row("000538", 999.0, "offline_demo_fixture", "2026-10-20", "2026-10-20T09:10:00Z")
    )
    assert "000538" not in desktop.verified_quotes(repo)
