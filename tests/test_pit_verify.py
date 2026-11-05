"""WP1 verification helpers under test — no network, no PDFs, no real data.

The point of these tests is that the *checks themselves* must not be able to lie:
a number read from the wrong column, or a filing matched to the wrong year, would make
an unverified dataset look verified. So every parser rule that was added because of a real
filing gets a small fixture here.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from investment_os.research.pit.store import PitStore
from investment_os.research.pit.verify import (
    _looks_like_annual_report,
    delisting_check,
    detect_unit,
    extract_fields,
    normalize_cn,
    parse_amount,
    parse_report_period,
)


def test_normalize_joins_split_labels_but_keeps_column_gaps():
    assert normalize_cn("归属于上市 公司股东的 净利润 -121,603,071.36") == (
        "归属于上市公司股东的净利润 -121,603,071.36"
    )


def test_normalize_rejoins_numbers_split_after_thousands_separator():
    assert normalize_cn("净利润 134, 778 126, 607") == "净利润 134,778 126,607"


def test_parse_amount_handles_parentheses_and_dashes():
    assert parse_amount("(49,478,429,211.96)") == -49478429211.96
    assert parse_amount("（1,234.5）") == -1234.5
    assert parse_amount("—") is None
    assert parse_amount("1,830.21") == 1830.21


def test_detect_unit_reads_the_table_header():
    assert detect_unit("主要会计数据 单位：人民币百万元") == ("百万元", 1_000_000.0)
    assert detect_unit("主要会计数据 单位：元 币种：人民币") == ("元", 1.0)


def test_extract_fields_prefers_the_main_table_and_skips_prose():
    page = (
        "主要会计数据及财务指标 单位：人民币百万元\n"
        "营业收入 2,937,981 3,012,812\n"
        "归属于母公司股东的净利润 164,676 161,414\n"
        "经营活动产生的现金流量净额 406,532 456,847\n"
        "基本每股收益（人民币元） 0.90 0.88\n"
        "期末总股本（亿股） 1,830.21 1,830.21\n"
        "归属于母公司股东的净利润除以该会计年度已发行股份之数 1,830.21 亿股计算。\n"
    )
    fields = extract_fields([page])
    assert fields["parent_net_profit"]["value"] == 164676
    assert fields["parent_net_profit"]["value_cny"] == pytest.approx(1.64676e11)
    assert fields["cfo"]["value_cny"] == pytest.approx(4.06532e11)
    assert fields["eps_basic"]["value"] == 0.90
    assert fields["total_share"]["value_cny"] == pytest.approx(1.83021e11)


def test_extract_fields_honours_a_unit_printed_inside_the_label():
    page = (
        "主要会计数据\n"
        "归属于上市公司股东的净利润（千元） 43,945,411 38,537,237\n"
        "总股本（千股） 120,925,514 121,281,556\n"
    )
    fields = extract_fields([page])
    assert fields["parent_net_profit"]["unit"] == "千元"
    assert fields["parent_net_profit"]["value_cny"] == pytest.approx(4.3945411e10)
    assert fields["total_share"]["value_cny"] == pytest.approx(1.20925514e11)


def test_extract_fields_returns_nothing_for_unreadable_pdfs():
    # 招商银行's filing extracts as mojibake — no field may be invented from it.
    assert extract_fields(["ᅱഅၿྛٺܢႵཋ܄ඳ 2024୍؇Бۡ"]) == {}


def test_annual_report_titles_exclude_documents_about_the_report():
    assert _looks_like_annual_report("贵州茅台2024年年度报告")
    assert _looks_like_annual_report("2021年年度报告（更正后）")
    assert not _looks_like_annual_report("2019年度报告补充公告")
    assert not _looks_like_annual_report("独立董事年度报告工作制度（2025年修订）")
    assert not _looks_like_annual_report("关于2025年年度报告编制及审计进展情况的公告")


def test_report_period_from_title():
    assert parse_report_period("贵州茅台2024年年度报告") == "2024-12-31"
    assert parse_report_period("中国石油2025年年报") == "2025-12-31"
    assert parse_report_period("万科A：2026年一季度报告") == "2026-03-31"
    assert parse_report_period("2025年半年度报告") == "2025-06-30"
    assert parse_report_period("2024年第三季度报告") == "2024-09-30"


def _calendar(start: str = "2016-01-01", end: str = "2026-12-31") -> list[str]:
    days = []
    cursor, stop = date.fromisoformat(start), date.fromisoformat(end)
    while cursor <= stop:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return days


def test_delisting_check_flags_facts_published_after_the_last_trading_day(tmp_path):
    store = PitStore(tmp_path / "pit.db")
    store.upsert_securities(
        [
            {
                "symbol": "sh.600000", "name": "退市测试", "exchange": "sh", "board": "主板",
                "ipo_date": "2000-01-04", "out_date": "2020-01-03", "is_delisted": True,
            }
        ],
        source="test",
        fetched_at="2026-11-05T00:00:00",
    )
    store.upsert_facts(
        "sh.600000",
        [
            {"period_end": "2019-12-31", "field": "net_profit", "value": 1.0,
             "unit": "元", "announced_at": "2020-03-31"},
            {"period_end": "2020-12-31", "field": "net_profit", "value": 2.0,
             "unit": "元", "announced_at": "2021-03-31"},
        ],
        calendar=_calendar(),
        source="test",
        observed_at="2026-11-05T00:00:00",
        batch="test",
    )
    payload = delisting_check(store)
    assert payload["delisted_symbols_with_facts_after_out_date"] == 1
    # 2019-12-31 predates the delisting and its late filing is legitimate; 2020-12-31 does not.
    assert payload["facts_after_out_date"] == 1


def test_tradable_facts_drop_periods_that_start_after_the_listing_ended(tmp_path):
    store = PitStore(tmp_path / "pit.db")
    store.upsert_securities(
        [
            {
                "symbol": "sh.600000", "name": "退市测试", "exchange": "sh", "board": "主板",
                "ipo_date": "2000-01-04", "out_date": "2020-01-03", "is_delisted": True,
            },
            {
                "symbol": "sh.600001", "name": "正常测试", "exchange": "sh", "board": "主板",
                "ipo_date": "2000-01-04", "out_date": None, "is_delisted": False,
            },
        ],
        source="test",
        fetched_at="2026-11-05T00:00:00",
    )
    facts = [
        {"period_end": "2019-12-31", "field": "net_profit", "value": 1.0,
         "unit": "元", "announced_at": "2020-03-31"},
        {"period_end": "2020-12-31", "field": "net_profit", "value": 2.0,
         "unit": "元", "announced_at": "2021-03-31"},
    ]
    for symbol in ("sh.600000", "sh.600001"):
        store.upsert_facts(
            symbol, facts, calendar=_calendar(), source="test",
            observed_at="2026-11-05T00:00:00", batch="test",
        )
    assert store.facts_as_of("sh.600000", "2022-01-04")["net_profit"]["value"] == 2.0
    tradable = store.tradable_facts_as_of("sh.600000", "2022-01-04")
    assert tradable["net_profit"]["period_end"] == "2019-12-31"
    assert store.tradable_facts_as_of("sh.600001", "2022-01-04")["net_profit"]["value"] == 2.0
