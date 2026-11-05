"""单公司事实面板：只读、口径、缺失与退市边界。

这些测试守的是「面板不能骗人」——归母必须标推算、合并不能当归母、
缺失必须 None、退市后的事实不能出现在面板里。
"""

from __future__ import annotations

import hashlib
from datetime import date, timedelta

import pytest

from investment_os.research.pit.panel import build_company_panel
from investment_os.research.pit.store import PitStore


def _calendar(start: str = "2016-01-01", end: str = "2026-12-31") -> list[str]:
    days = []
    cursor, stop = date.fromisoformat(start), date.fromisoformat(end)
    while cursor <= stop:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return days


CALENDAR = _calendar()


def _fact(period_end: str, field: str, value: float, announced_at: str, unit: str = "元"):
    return {
        "period_end": period_end,
        "field": field,
        "value": value,
        "unit": unit,
        "announced_at": announced_at,
    }


@pytest.fixture()
def pit(tmp_path):
    path = tmp_path / "pit.db"
    store = PitStore(path)
    store.upsert_securities(
        [
            {
                "symbol": "sh.600519", "name": "贵州茅台", "exchange": "sh", "board": "主板",
                "ipo_date": "2001-08-27", "out_date": None, "is_delisted": False,
            },
            {
                "symbol": "sh.600225", "name": "退市卓朗", "exchange": "sh", "board": "主板",
                "ipo_date": "2000-01-01", "out_date": "2025-03-06", "is_delisted": True,
            },
            {
                "symbol": "sz.300750", "name": "亏损样本", "exchange": "sz", "board": "创业板",
                "ipo_date": "2018-06-11", "out_date": None, "is_delisted": False,
            },
        ],
        source="test",
        fetched_at="2026-11-05T00:00:00",
    )
    common = [
        _fact("2025-12-31", "net_profit", 85_310_324_833.67, "2026-04-17"),
        _fact("2025-12-31", "eps_ttm", 65.736665, "2026-04-17", "元/股"),
        _fact("2025-12-31", "total_share", 1_252_270_215.0, "2026-04-17", "股"),
        _fact("2025-12-31", "main_revenue", 172_054_171_890.91, "2026-04-17"),
        _fact("2025-12-31", "roe_avg", 0.34462, "2026-04-17", "比率"),
        _fact("2025-12-31", "liability_to_asset", 0.164154, "2026-04-17", "比率"),
        _fact("2025-12-31", "cfo_to_np", 0.721158, "2026-04-17", "比率"),
    ]
    store.upsert_facts(
        "sh.600519", common, calendar=CALENDAR, source="baostock",
        observed_at="2026-11-05T00:00:00", batch="test",
    )
    store.upsert_facts(
        "sh.600225",
        [
            _fact("2024-12-31", "net_profit", -809_183_952.52, "2025-04-30"),
            _fact("2024-12-31", "eps_ttm", -0.24, "2025-04-30", "元/股"),
            _fact("2024-12-31", "total_share", 3_411_394_363.0, "2025-04-30", "股"),
            # 退市后的期次：必须被面板过滤掉
            _fact("2025-12-31", "net_profit", -946_875_746.23, "2026-04-30"),
            _fact("2025-12-31", "eps_ttm", -0.28, "2026-04-30", "元/股"),
            _fact("2025-12-31", "total_share", 3_411_394_363.0, "2026-04-30", "股"),
        ],
        calendar=CALENDAR, source="baostock", observed_at="2026-11-05T00:00:00", batch="test",
    )
    store.upsert_facts(
        "sz.300750",
        [
            _fact("2025-12-31", "net_profit", -1_000_000.0, "2026-04-20"),
            _fact("2025-12-31", "eps_ttm", -0.50, "2026-04-20", "元/股"),
            _fact("2025-12-31", "total_share", 100_000_000.0, "2026-04-20", "股"),
        ],
        calendar=CALENDAR, source="baostock", observed_at="2026-11-05T00:00:00", batch="test",
    )
    return path


def test_covered_panel_marks_parent_profit_as_derived(pit):
    panel = build_company_panel("600519", db_path=pit, as_of="2026-11-05")
    assert panel["coverage"] == "COVERED"
    assert panel["period"]["end"] == "2025-12-31"
    assert panel["period"]["available_from"] > panel["period"]["announced_at"]

    by_key = {field["key"]: field for field in panel["fields"]}
    parent = by_key["parent_net_profit"]
    assert parent["kind"] == "derived"
    assert parent["value"] == pytest.approx(65.736665 * 1_252_270_215.0)
    assert "推算" in parent["label"]

    consolidated = by_key["net_profit"]
    assert consolidated["kind"] == "fact"
    assert consolidated["value"] == pytest.approx(85_310_324_833.67)
    assert consolidated["note"] and "不能当归母" in consolidated["note"]


def test_missing_fields_are_unknown_not_zero(pit):
    panel = build_company_panel("600519", db_path=pit, as_of="2026-11-05")
    by_key = {field["key"]: field for field in panel["fields"]}
    for key in ("cfo_absolute", "net_debt", "industry_median_pe"):
        assert by_key[key]["value"] is None
        assert by_key[key]["kind"] == "unknown"
        assert by_key[key]["display"] is None


def test_uncovered_symbol_is_reported_not_filled(pit):
    panel = build_company_panel("000001", db_path=pit, as_of="2026-11-05")
    assert panel["coverage"] == "UNCOVERED"
    assert panel["fields"] == []
    assert any("不会用行业均值" in warning for warning in panel["warnings"])


def test_delisted_company_drops_post_delisting_periods(pit):
    panel = build_company_panel("600225", db_path=pit, as_of="2026-11-05")
    assert panel["coverage"] == "COVERED"
    assert panel["period"]["end"] == "2024-12-31"
    assert any("退市" in warning for warning in panel["warnings"])


def test_negative_earnings_disable_the_pe_model(pit):
    panel = build_company_panel("300750", db_path=pit, as_of="2026-11-05")
    assert panel["model"]["pe_applicable"] is False
    assert panel["model"]["prefill_eps"] is None
    assert "PE 模型不适用" in panel["model"]["reason"]


def test_invalid_symbol_is_rejected():
    with pytest.raises(ValueError):
        build_company_panel("60051")
    with pytest.raises(ValueError):
        build_company_panel("60051a")


def test_panel_does_not_modify_the_database(pit):
    before = hashlib.sha256(pit.read_bytes()).hexdigest()
    build_company_panel("600519", db_path=pit, as_of="2026-11-05")
    build_company_panel("600225", db_path=pit, as_of="2026-11-05")
    after = hashlib.sha256(pit.read_bytes()).hexdigest()
    assert before == after


def test_missing_database_is_unavailable_not_empty(pit, tmp_path):
    panel = build_company_panel("600519", db_path=tmp_path / "nope.db", as_of="2026-11-05")
    assert panel["coverage"] == "UNAVAILABLE"
    assert panel["coverage_note"]
