"""R-1 回归：演示/离线价格永远不得进入正式估值。

背景（已核实，非假设）：`quotes_daily` 表没有 `is_demo` 字段，唯一可用的信号是 Provider
写进 `source` 的字符串。正式账本里此刻就躺着 8 条 `offline_demo_fixture` 报价，且与真实的
AKShare 报价落在**同一个交易日**上（例如 600519 演示价 1550 vs 真实价 1263）。

因此 `investment_os/storage/quote_quality.py` 里那个字符串判断，就是"假价格"与"真估值"之间
唯一的一道门。本文件把这道门钉住：谁删掉它，测试就会红。

注：桌面适配器 `investment_os/api/desktop.py` 也复用同一份规则；该模块依赖 fastapi，本环境
未安装，故相关断言用 importorskip 保护（见文件末尾）。
"""

from __future__ import annotations

from datetime import date

import pytest

from investment_os.portfolio.calculator import calculate_portfolio
from investment_os.seed import seed_database
from investment_os.storage.quote_quality import is_demo_source, newest_verified_quotes

# 取自正式账本里实际出现过的 source 值（见 README §11）。
REAL_SOURCES = (
    "AKShare/Eastmoney",
    "AKShare/Tencent A-share",
    "AKShare/Tencent ETF",
    "broker_screenshot_user_supplied",
)

DEMO_SOURCES = (
    "offline_demo_fixture",
    "demo",
    "local_fixture",
    "OFFLINE",
    "DemoFixture",
    "offline",  # `refresh --offline` 写入的 provider 名片段
)


def _quote(symbol: str, close: float, source: str, *, fetched_at: str, data_date: str = "2026-10-09") -> dict:
    return {
        "symbol": symbol, "market": "CN", "data_date": data_date, "close": close,
        "previous_close": None, "currency": "CNY", "source": source, "fetched_at": fetched_at,
    }


# ------------------------------------------------------------------ 来源判定

@pytest.mark.parametrize("source", REAL_SOURCES)
def test_real_sources_are_not_flagged(source):
    assert is_demo_source(source) is False


@pytest.mark.parametrize("source", DEMO_SOURCES)
def test_demo_sources_are_flagged(source):
    assert is_demo_source(source) is True


def test_missing_source_is_not_demo():
    assert is_demo_source(None) is False
    assert is_demo_source("") is False


# ------------------------------------------------- 挑选逻辑（最新一条不能是演示价）

def test_newest_demo_row_never_beats_an_older_real_row():
    """离线回退会写入更新的 fetched_at —— 这是最真实的污染路径。"""
    rows = [
        _quote("000538", 51.4, "AKShare/Tencent A-share", fetched_at="2026-10-09T09:00:00Z"),
        _quote("000538", 999.0, "offline_demo_fixture", fetched_at="2026-10-13T09:00:00Z"),
    ]
    picked = newest_verified_quotes(rows)
    assert picked["000538"]["close"] == 51.4
    assert picked["000538"]["source"] == "AKShare/Tencent A-share"


def test_newest_real_row_wins_among_several_real_sources():
    rows = [
        _quote("159516", 0.622, "AKShare/Tencent ETF", fetched_at="2026-10-09T08:00:00Z"),
        _quote("159516", 0.630, "AKShare/Eastmoney", fetched_at="2026-10-09T10:00:00Z"),
        _quote("159516", 0.622, "offline_demo_fixture", fetched_at="2026-10-09T09:00:00Z"),
    ]
    picked = newest_verified_quotes(rows)
    assert picked["159516"]["close"] == 0.630
    assert picked["159516"]["source"] == "AKShare/Eastmoney"


def test_symbol_with_only_demo_rows_stays_unvalued():
    picked = newest_verified_quotes(
        [_quote("600519", 1550.0, "offline_demo_fixture", fetched_at="2026-10-13T09:00:00Z")]
    )
    assert picked == {}


# ------------------------------------------------------- 端到端：不能改变真实市值

def test_demo_price_cannot_move_a_real_portfolio_value(repo):
    seed_database(repo)
    before = {p["symbol"]: p for p in calculate_portfolio(repo)["positions"]}
    assert before["159516"]["basis"] == "historical_snapshot"
    assert before["159516"]["market_value"] == pytest.approx(4_913.80)

    # 一条明显偏离的离线回退价，带着更新的抓取时间落到同一个交易日。
    repo.upsert_quote(_quote("159516", 0.90, "offline_demo_fixture", fetched_at="2026-10-13T09:00:00Z"))

    # 存储层照样把它交出来 —— 说明这道门不在数据库里，只在读取边界。
    assert {q["symbol"]: q for q in repo.latest_quotes()}["159516"]["close"] == 0.90

    as_of = date(2026, 10, 13)

    # 不做过滤的话，它会真的改掉市值。这条断言是护栏的"承重证明"：
    # 如果有人删掉过滤，前面的断言就变得毫无意义，而这一条会红。
    naive = {p["symbol"]: p for p in calculate_portfolio(repo, as_of=as_of)["positions"]}
    assert naive["159516"]["basis"] == "latest_quote"
    assert naive["159516"]["market_value"] == pytest.approx(0.90 * 7_900)

    # 桌面接口实际走的是这条路径：价格被丢掉，持仓退回截图基线。
    guarded = calculate_portfolio(
        repo, as_of=as_of, quotes_override=newest_verified_quotes(repo.latest_quotes())
    )
    position = {p["symbol"]: p for p in guarded["positions"]}["159516"]
    assert position["basis"] == "historical_snapshot"
    assert position["market_value"] == pytest.approx(4_913.80)


# ------------------------------------------------------------ 桌面适配器复用同一道门

def test_desktop_adapter_shares_the_single_guard(repo):
    """护栏只有一份实现；适配器不得再抄一份自己的 marker 列表。"""
    desktop = pytest.importorskip(
        "investment_os.api.desktop", reason="桌面桥依赖 fastapi，当前环境未安装"
    )
    assert not hasattr(desktop, "_is_demo_source"), "过滤规则应只在 quote_quality 里实现一次"

    repo.upsert_quote(_quote("000538", 51.4, "AKShare/Tencent A-share", fetched_at="2026-10-09T09:00:00Z"))
    repo.upsert_quote(_quote("000538", 999.0, "offline_demo_fixture", fetched_at="2026-10-13T09:00:00Z"))

    assert desktop.verified_quotes(repo)["000538"]["source"] == "AKShare/Tencent A-share"
