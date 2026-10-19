"""盘中行情服务：解析、故障切换、交易时段与过期判定。

全部使用注入的假行情文本与固定时钟，不访问网络、不读账本。真实网络验收在
`CURRENT_TASK.md` 的实机记录里，单元测试只钉住逻辑。
"""

from __future__ import annotations

import json
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from investment_os.data.intraday import (
    QuoteInputError,
    QuoteService,
    clock_state,
    default_symbols,
    normalize_symbol,
)

CN = ZoneInfo("Asia/Shanghai")

TENCENT_STOCK = (
    'v_sh600519="1~贵州茅台~600519~1337.37~1329.00~1322.50~25079~15286~9793~1337.00~3~'
    "1336.90~1~1336.51~2~1336.40~1~1336.35~1~1337.75~4~1337.76~4~1337.80~5~1337.82~1~"
    "1337.86~1~~20261019113627~8.37~0.63~1348.60~1321.00~1337.37/25079/3359734690~25079~"
    '335973~0.20~20.53~~1348.60~1321.00~2.08~16718.22~16718.22~6.65~1461.90~1196.10~1.41~'
    "-7~1339.64~18.78~20.31~~~0.04~335973.4690~0.0000~0~   A~GP-A~-0.87~3.83~3.89~32.41~"
    '27.30~1539.98~1151.01~7.52~4.88~6.73~1250081601~1250081601~-30.43~-1.73~1250081601~'
    '~~-4.68~0.14~~CNY~0~___D__F__N~1336.00~26~";'
)

TENCENT_INDEX = (
    'v_sh000001="1~上证指数~000001~3722.20~3716.28~3694.12~276302084~0~0~0.00~0~0.00~0~'
    "0.00~0~0.00~0~0.00~0~0.00~0~0.00~0~0.00~0~0.00~0~0.00~0~~20261019113600~5.92~0.16~"
    "3733.86~3692.29~3722.20/276302084/462222094230~276302084~46222209~0.57~16.16~~3733.86~"
    "3692.29~1.12~582293.92~649811.21~0.00~-1~-1~1.16~0~3709.76~~~~~~46222209.4231~0.0000~"
    '0~ ~ZS~-6.21~-1.98~~~~4258.86~3674.82~-2.65~-4.27~-1.11~4855822537804~~0.99~-9.49~'
    '4855822537804~~~-3.06~-0.02~~CNY~0~~0.00~0~";'
)

SINA_STOCK = (
    'var hq_str_sh600519="贵州茅台,1322.500,1329.000,1337.370,1348.600,1321.000,1337.000,'
    "1337.750,2507938,3359734690.000,300,1337.000,100,1336.900,200,1336.510,100,1336.400,"
    "100,1336.350,400,1337.750,400,1337.760,500,1337.800,100,1337.820,100,1337.860,"
    '2026-10-19,11:30:00,00,";'
)

EASTMONEY_STOCK = json.dumps(
    {
        "rc": 0,
        "data": {
            "f43": 133737,
            "f47": 25079,
            "f48": 3359734690.0,
            "f57": "600519",
            "f58": "贵州茅台",
            "f59": 2,
            "f60": 132900,
            "f86": 1792380867,
            "f169": 837,
            "f170": 63,
        },
    }
)


def _fixed(hour: int, minute: int, *, day: int = 19) -> datetime:
    return datetime(2026, 10, day, hour, minute, tzinfo=CN)


class FakeTransport:
    def __init__(self, *, tencent: str | None = None, sina: str | None = None, eastmoney: str | None = None):
        self.tencent = tencent
        self.sina = sina
        self.eastmoney = eastmoney
        self.calls: list[str] = []

    def __call__(self, url: str, headers=None) -> str:
        self.calls.append(url)
        if "qt.gtimg.cn" in url:
            if self.tencent is None:
                raise urllib.error.URLError("tencent down")
            return self.tencent
        if "hq.sinajs.cn" in url:
            if self.sina is None:
                raise urllib.error.URLError("sina down")
            return self.sina
        if "push2.eastmoney.com" in url:
            if self.eastmoney is None:
                raise urllib.error.URLError("eastmoney down")
            return self.eastmoney
        raise AssertionError(f"unexpected url {url}")


def test_tencent_parses_price_prev_pct_amount_and_time():
    transport = FakeTransport(tencent=TENCENT_STOCK)
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))
    payload = service.snapshot(["600519"])

    assert payload["market_state"] == "lunch"
    assert payload["providers"] == ["腾讯财经"]
    quote = payload["quotes"][0]
    assert quote["symbol"] == "600519"
    assert quote["name"] == "贵州茅台"
    assert quote["price"] == pytest.approx(1337.37)
    assert quote["previous_close"] == pytest.approx(1329.00)
    assert quote["change"] == pytest.approx(8.37)
    assert quote["change_pct"] == pytest.approx(0.0063)
    assert quote["amount"] == pytest.approx(3_359_730_000)
    assert quote["quote_time"] == "2026-10-19T11:36:27+08:00"
    assert quote["source"] == "腾讯财经"
    assert quote["is_stale"] is False


def test_index_and_etf_asset_types():
    transport = FakeTransport(tencent=TENCENT_STOCK + TENCENT_INDEX)
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))
    payload = service.snapshot(["600519", "sh000001", "159567"])

    by_symbol = {q["symbol"]: q for q in payload["quotes"]}
    assert by_symbol["sh000001"]["asset_type"] == "index"
    assert by_symbol["sh000001"]["price"] == pytest.approx(3722.20)
    assert by_symbol["600519"]["asset_type"] == "stock"
    # 159567 is absent from the fake Tencent body; it must not be fabricated.
    assert "159567" not in by_symbol
    assert any(item.get("symbol") == "159567" for item in payload["errors"])


def test_failover_tencent_to_sina():
    transport = FakeTransport(tencent=None, sina=SINA_STOCK)
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))
    payload = service.snapshot(["600519"])

    assert payload["providers"] == ["新浪财经"]
    quote = payload["quotes"][0]
    assert quote["source"] == "新浪财经"
    assert quote["price"] == pytest.approx(1337.37)
    assert quote["change_pct"] == pytest.approx(0.0063, abs=1e-5)
    assert quote["quote_time"] == "2026-10-19T11:30:00+08:00"
    assert any(item.get("provider") == "腾讯财经" for item in payload["errors"])


def test_failover_to_eastmoney_when_both_text_sources_fail():
    transport = FakeTransport(tencent=None, sina=None, eastmoney=EASTMONEY_STOCK)
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))
    payload = service.snapshot(["600519"])

    assert payload["providers"] == ["东方财富"]
    quote = payload["quotes"][0]
    assert quote["source"] == "东方财富"
    assert quote["price"] == pytest.approx(1337.37)
    assert quote["previous_close"] == pytest.approx(1329.00)
    assert quote["change_pct"] == pytest.approx(0.0063)


def test_all_providers_fail_returns_errors_and_no_zero_price():
    transport = FakeTransport()
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))
    payload = service.snapshot(["600519"])

    assert payload["quotes"] == []
    assert payload["providers"] == []
    assert payload["errors"]
    assert all("price" not in item for item in payload["errors"])


@pytest.mark.parametrize(
    ("hour", "minute", "state", "label"),
    [
        (9, 0, "pre_open", "未开盘"),
        (9, 20, "auction", "集合竞价"),
        (10, 0, "trading", "交易中"),
        (12, 0, "lunch", "午间休市"),
        (14, 30, "trading", "交易中"),
        (15, 30, "closed", "已收盘"),
    ],
)
def test_clock_state(hour, minute, state, label):
    clock = clock_state(_fixed(hour, minute))
    assert (clock.state, clock.label) == (state, label)


def test_weekend_is_closed():
    clock = clock_state(datetime(2026, 10, 17, 10, 0, tzinfo=CN))  # Saturday
    assert clock.state == "weekend"
    assert clock.is_trading_day is False


def test_weekday_holiday_detected_from_stale_quote_date():
    transport = FakeTransport(tencent=TENCENT_STOCK.replace("20261019113627", "20261016150000"))
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(10, 0))
    payload = service.snapshot(["600519"])

    assert payload["market_state"] == "closed"
    assert payload["market_state_label"] == "休市（今日无行情）"
    assert payload["quotes"][0]["is_stale"] is True
    assert "2026-10-16" in payload["quotes"][0]["stale_reason"]


def test_cache_avoids_second_fetch_and_force_bypasses_it():
    transport = FakeTransport(tencent=TENCENT_STOCK)
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))

    first = service.snapshot(["600519"])
    second = service.snapshot(["600519"])
    assert first["served_from_cache"] is False
    assert second["served_from_cache"] is True
    assert len(transport.calls) == 1

    service.snapshot(["600519"], force=True)
    assert len(transport.calls) == 2


def test_failed_refetch_keeps_last_good_board():
    transport = FakeTransport(tencent=TENCENT_STOCK)
    service = QuoteService(fetch_text=transport, now=lambda: _fixed(11, 46))
    service.snapshot(["600519"])

    transport.tencent = None
    transport.sina = None
    transport.eastmoney = None
    payload = service.snapshot(["600519"], force=True)

    assert payload["quotes"][0]["price"] == pytest.approx(1337.37)
    assert payload["served_from_cache"] is True
    assert "上次成功抓取" in payload["warning"]


def test_normalize_symbol_rules():
    assert normalize_symbol("600519").canonical == "600519"
    assert normalize_symbol("600519").asset_type == "stock"
    assert normalize_symbol("159567").asset_type == "etf"
    assert normalize_symbol("sh000001").asset_type == "index"
    assert normalize_symbol("000001").provider == "sz000001"
    assert normalize_symbol("000001").asset_type == "stock"
    with pytest.raises(QuoteInputError):
        normalize_symbol("AAPL")
    with pytest.raises(QuoteInputError):
        normalize_symbol("12345")


def test_default_symbols_are_deduplicated_and_include_indexes():
    symbols = default_symbols(["600519", "159567"], ["600519", "300750"])
    assert symbols == ["600519", "159567", "300750", "sh000001", "sz399001", "sz399006"]
