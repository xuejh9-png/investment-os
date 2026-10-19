"""Intraday quote service for the desktop bridge.

Why this module exists
----------------------
The ledger only stores *daily closes* (``quotes_daily``), and the frozen desktop
sidecar deliberately does not bundle akshare/pandas.  A 60-second quote board therefore
cannot reuse the research providers; it needs a small, dependency-free fetcher that talks
to public quote endpoints directly.

Hard boundaries (AGENTS.md §3/§7)
---------------------------------
* This module never reads or writes SQLite.  Intraday prices are display-only and must
  never become a valuation input.  The UI labels them "盘中参考价，不进入正式估值".
* No API keys, no cookies, no anti-bot bypass.  Only public, documented-by-use endpoints.
* No new third-party dependency: stdlib ``urllib`` + ``json`` join the existing frozen
  sidecar without growing it with pandas/akshare.
* Provider failover is explicit: Tencent -> Sina -> Eastmoney.  If all three fail the
  caller gets an empty quote list plus plain-Chinese errors, never a fabricated zero.

The module is pure enough to unit-test without FastAPI: inject ``fetch_text`` and
``now`` and it runs anywhere.
"""

from __future__ import annotations

import json
import re
import threading
import time as _time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Callable, Iterable, Mapping
from zoneinfo import ZoneInfo

CN_TZ = ZoneInfo("Asia/Shanghai")

TENCENT_URL = "https://qt.gtimg.cn/q={}"
SINA_URL = "https://hq.sinajs.cn/list={}"
EASTMONEY_URL = (
    "https://push2.eastmoney.com/api/qt/stock/get"
    "?secid={secid}&fields=f43,f47,f48,f57,f58,f59,f60,f86,f169,f170"
)

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) InvestmentOS/0.1"
SINA_REFERER = "https://finance.sina.com.cn"

MAX_SYMBOLS = 60
TRADING_TTL_SECONDS = 55
CLOSED_TTL_SECONDS = 300

# Explicit index mapping: a bare ``000001`` is 平安银行, not 上证指数.
INDEX_ALIASES: dict[str, tuple[str, str]] = {
    "sh000001": ("sh000001", "上证指数"),
    "sz399001": ("sz399001", "深证成指"),
    "sz399006": ("sz399006", "创业板指"),
    "sh000300": ("sh000300", "沪深300"),
}

_ETF_PREFIXES = ("15", "16", "51", "56", "58")
_TENCENT_LINE = re.compile(r'v_([a-z]{2}\d{6})="(.*)"')
_SINA_LINE = re.compile(r'var hq_str_([a-z]{2}\d{6})="(.*)";?')


class QuoteInputError(ValueError):
    """A symbol outside the supported A-share / on-exchange ETF / index set."""


@dataclass(frozen=True)
class Symbol:
    canonical: str
    provider: str
    asset_type: str


@dataclass(frozen=True)
class MarketClock:
    state: str
    label: str
    is_trading_day: bool
    poll_after_seconds: int


@dataclass
class _Cached:
    stored_at: float
    payload: dict[str, Any]


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def normalize_symbol(raw: str) -> Symbol:
    """Turn ``600519`` / ``sh600519`` / ``159567`` into a provider-ready symbol.

    Bare six-digit codes keep their bare canonical form (the ledger uses bare codes).
    Indexes must be prefixed, because ``000001`` alone is a stock.
    """

    text = (raw or "").strip().lower().replace(".", "")
    if not text:
        raise QuoteInputError("空代码")

    if text in INDEX_ALIASES:
        canonical, _ = INDEX_ALIASES[text]
        return Symbol(canonical=canonical, provider=text, asset_type="index")

    if len(text) == 8 and text[:2] in {"sh", "sz"} and text[2:].isdigit():
        code = text[2:]
        asset_type = "etf" if code[:2] in _ETF_PREFIXES else "stock"
        return Symbol(canonical=text, provider=text, asset_type=asset_type)

    if len(text) == 6 and text.isdigit():
        prefix = "sh" if text[0] in "569" else "sz"
        asset_type = "etf" if text[:2] in _ETF_PREFIXES else "stock"
        return Symbol(canonical=text, provider=f"{prefix}{text}", asset_type=asset_type)

    raise QuoteInputError(f"只支持 6 位 A 股 / 场内 ETF 代码或 sh/sz 前缀指数：{raw}")


def clock_state(now: datetime) -> MarketClock:
    """Shanghai-session clock.  Holidays are resolved later from quote dates."""

    if now.weekday() >= 5:
        return MarketClock("weekend", "周末休市", False, CLOSED_TTL_SECONDS)
    current = now.time()
    if current < time(9, 15):
        return MarketClock("pre_open", "未开盘", True, 120)
    if current < time(9, 30):
        return MarketClock("auction", "集合竞价", True, 60)
    if current < time(11, 30):
        return MarketClock("trading", "交易中", True, 60)
    if current < time(13, 0):
        return MarketClock("lunch", "午间休市", True, CLOSED_TTL_SECONDS)
    if current < time(15, 0):
        return MarketClock("trading", "交易中", True, 60)
    return MarketClock("closed", "已收盘", True, CLOSED_TTL_SECONDS)


def _resolve_clock(now: datetime, quotes: Iterable[Mapping[str, Any]]) -> MarketClock:
    clock = clock_state(now)
    if clock.state not in {"trading", "auction"}:
        return clock
    dates = [str(q["quote_time"])[:10] for q in quotes if q.get("quote_time")]
    if not dates:
        return clock
    latest = max(dates)
    # Before 09:40 the provider may still be publishing yesterday's close; do not call
    # that a holiday.  After that, an all-yesterday board on a weekday is a closure.
    if latest < now.date().isoformat() and now.time() >= time(9, 40):
        return MarketClock("closed", "休市（今日无行情）", False, CLOSED_TTL_SECONDS)
    return clock


def _iso(value: datetime) -> str:
    return value.astimezone(CN_TZ).isoformat(timespec="seconds")


def _parse_tencent_time(raw: str) -> datetime | None:
    try:
        return datetime.strptime(raw, "%Y%m%d%H%M%S").replace(tzinfo=CN_TZ)
    except (TypeError, ValueError):
        return None


def _parse_iso_time(raw: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=CN_TZ)


def _source_url(provider_symbol: str) -> str:
    if provider_symbol.startswith("sh"):
        return f"https://gu.qq.com/sh{provider_symbol[2:]}"
    return f"https://gu.qq.com/sz{provider_symbol[2:]}"


def _eastmoney_secid(provider_symbol: str) -> str:
    return ("1." if provider_symbol.startswith("sh") else "0.") + provider_symbol[2:]


def _quote(
    *,
    symbol: Symbol,
    name: str | None,
    price: float | None,
    previous_close: float | None,
    change: float | None,
    change_pct: float | None,
    open_price: float | None,
    high: float | None,
    low: float | None,
    volume: float | None,
    amount: float | None,
    quote_time: datetime | None,
    source: str,
    source_url: str,
    fetched_at: datetime,
) -> dict[str, Any] | None:
    if price is None or price <= 0:
        return None
    if previous_close is not None and previous_close > 0:
        computed = price - previous_close
        if change is None:
            change = computed
        if change_pct is None:
            change_pct = computed / previous_close
    return {
        "symbol": symbol.canonical,
        "code": symbol.provider[2:],
        "name": name or symbol.provider,
        "asset_type": symbol.asset_type,
        "price": price,
        "previous_close": previous_close,
        "change": change,
        "change_pct": change_pct,
        "open": open_price,
        "high": high,
        "low": low,
        "volume": volume,
        "amount": amount,
        "quote_time": _iso(quote_time) if quote_time else None,
        "fetched_at": _iso(fetched_at),
        "source": source,
        "source_url": source_url,
    }


def _fetch_text(url: str, headers: Mapping[str, str] | None = None) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(request, timeout=6) as response:  # noqa: S310 - fixed https hosts
        return response.read().decode("gbk", "replace")


def _plain_error(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.URLError):
        return "网络连接失败"
    if isinstance(exc, TimeoutError):
        return "请求超时"
    if isinstance(exc, (ValueError, KeyError)):
        return "行情源返回格式异常"
    return "行情源暂时不可用"


class QuoteService:
    """Fetch + cache intraday quotes.  Never touches the ledger."""

    def __init__(
        self,
        *,
        fetch_text: Callable[[str, Mapping[str, str] | None], str] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._fetch_text = fetch_text or _fetch_text
        self._now = now or (lambda: datetime.now(CN_TZ))
        self._cache: dict[tuple[str, ...], _Cached] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ public
    def snapshot(self, symbols: Iterable[str], *, force: bool = False) -> dict[str, Any]:
        now = self._now().astimezone(CN_TZ)
        wanted: list[Symbol] = []
        errors: list[dict[str, str]] = []
        for raw in list(symbols)[:MAX_SYMBOLS]:
            try:
                item = normalize_symbol(raw)
            except QuoteInputError as exc:
                errors.append({"symbol": str(raw), "reason": str(exc)})
                continue
            if all(existing.canonical != item.canonical for existing in wanted):
                wanted.append(item)

        clock = clock_state(now)
        ttl = TRADING_TTL_SECONDS if clock.state in {"trading", "auction"} else CLOSED_TTL_SECONDS
        key = tuple(item.canonical for item in wanted)

        if not force and key in self._cache:
            cached = self._cache[key]
            if _time.monotonic() - cached.stored_at < ttl:
                payload = dict(cached.payload)
                payload["served_from_cache"] = True
                payload["cache_age_seconds"] = int(_time.monotonic() - cached.stored_at)
                return payload

        quotes, provider_errors, providers = self._collect(wanted, now)
        errors.extend(provider_errors)
        resolved = _resolve_clock(now, quotes.values())
        stale_count = 0
        for quote in quotes.values():
            stale, reason = _is_stale(quote, now, resolved)
            quote["is_stale"] = stale
            quote["stale_reason"] = reason
            stale_count += 1 if stale else 0

        payload: dict[str, Any] = {
            "fetched_at": _iso(now),
            "market_state": resolved.state,
            "market_state_label": resolved.label,
            "is_trading_day": resolved.is_trading_day,
            "poll_after_seconds": resolved.poll_after_seconds,
            "quotes": sorted(quotes.values(), key=lambda q: (q["asset_type"] != "index", q["symbol"])),
            "errors": errors,
            "providers": providers,
            "stale_count": stale_count,
            "served_from_cache": False,
            "cache_age_seconds": 0,
            "is_demo": False,
            "notice": "盘中参考价，不进入正式估值；收盘价与估值仍以账本为准。",
        }

        if quotes:
            with self._lock:
                self._cache[key] = _Cached(stored_at=_time.monotonic(), payload=payload)
        elif key in self._cache:
            # Every provider failed: keep the last good board, but say it is old.
            cached = self._cache[key]
            fallback = dict(cached.payload)
            fallback["served_from_cache"] = True
            fallback["cache_age_seconds"] = int(_time.monotonic() - cached.stored_at)
            fallback["errors"] = errors
            fallback["warning"] = "行情源暂不可用，显示上次成功抓取的数据"
            return fallback

        return payload

    # ----------------------------------------------------------------- providers
    def _collect(
        self, wanted: list[Symbol], now: datetime
    ) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]], list[str]]:
        quotes: dict[str, dict[str, Any]] = {}
        errors: list[dict[str, str]] = []
        providers: list[str] = []

        for name, fetch in (
            ("腾讯财经", self._tencent),
            ("新浪财经", self._sina),
            ("东方财富", self._eastmoney),
        ):
            missing = [item for item in wanted if item.canonical not in quotes]
            if not missing:
                break
            try:
                fetched = fetch(missing, now)
            except Exception as exc:  # noqa: BLE001 - every provider failure is reported, not raised
                errors.append({"provider": name, "reason": _plain_error(exc)})
                continue
            if fetched:
                quotes.update(fetched)
                providers.append(name)
            else:
                errors.append({"provider": name, "reason": "未返回可用报价"})

        for item in wanted:
            if item.canonical not in quotes:
                errors.append({"symbol": item.canonical, "reason": "三个免费源都没有返回可用报价"})
        return quotes, errors, providers

    def _tencent(self, wanted: list[Symbol], now: datetime) -> dict[str, dict[str, Any]]:
        url = TENCENT_URL.format(",".join(item.provider for item in wanted))
        text = self._fetch_text(url, None)
        by_provider = {item.provider: item for item in wanted}
        result: dict[str, dict[str, Any]] = {}
        for chunk in text.split(";"):
            match = _TENCENT_LINE.search(chunk.strip())
            if not match:
                continue
            provider_symbol, body = match.group(1), match.group(2)
            item = by_provider.get(provider_symbol)
            if item is None:
                continue
            fields = body.split("~")
            if len(fields) < 38:
                continue
            quote = _quote(
                symbol=item,
                name=fields[1] or None,
                price=_float(fields[3]),
                previous_close=_float(fields[4]),
                change=_float(fields[31]),
                change_pct=(_float(fields[32]) / 100 if _float(fields[32]) is not None else None),
                open_price=_float(fields[5]),
                high=_float(fields[33]),
                low=_float(fields[34]),
                volume=_float(fields[36]),
                amount=(_float(fields[37]) * 10_000 if _float(fields[37]) is not None else None),
                quote_time=_parse_tencent_time(fields[30]),
                source="腾讯财经",
                source_url=_source_url(provider_symbol),
                fetched_at=now,
            )
            if quote:
                result[item.canonical] = quote
        return result

    def _sina(self, wanted: list[Symbol], now: datetime) -> dict[str, dict[str, Any]]:
        url = SINA_URL.format(",".join(item.provider for item in wanted))
        text = self._fetch_text(url, {"Referer": SINA_REFERER})
        by_provider = {item.provider: item for item in wanted}
        result: dict[str, dict[str, Any]] = {}
        for line in text.splitlines():
            match = _SINA_LINE.search(line.strip())
            if not match:
                continue
            provider_symbol, body = match.group(1), match.group(2)
            item = by_provider.get(provider_symbol)
            if item is None:
                continue
            fields = body.split(",")
            if len(fields) < 32:
                continue
            quote_time = None
            try:
                quote_time = datetime.strptime(f"{fields[30]} {fields[31]}", "%Y-%m-%d %H:%M:%S").replace(
                    tzinfo=CN_TZ
                )
            except (ValueError, IndexError):
                quote_time = None
            quote = _quote(
                symbol=item,
                name=fields[0] or None,
                price=_float(fields[3]),
                previous_close=_float(fields[2]),
                change=None,
                change_pct=None,
                open_price=_float(fields[1]),
                high=_float(fields[4]),
                low=_float(fields[5]),
                volume=_float(fields[8]),
                amount=_float(fields[9]),
                quote_time=quote_time,
                source="新浪财经",
                source_url=f"https://finance.sina.com.cn/realstock/company/{provider_symbol}/nc.shtml",
                fetched_at=now,
            )
            if quote:
                result[item.canonical] = quote
        return result

    def _eastmoney(self, wanted: list[Symbol], now: datetime) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for item in wanted:
            url = EASTMONEY_URL.format(secid=_eastmoney_secid(item.provider))
            text = self._fetch_text(url, None)
            payload = json.loads(text)
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, dict):
                continue
            scale = 10 ** int(data.get("f59") or 2)
            quote_time = None
            timestamp = _float(data.get("f86"))
            if timestamp:
                quote_time = datetime.fromtimestamp(timestamp, CN_TZ)
            quote = _quote(
                symbol=item,
                name=data.get("f58") or None,
                price=(_float(data.get("f43")) / scale if _float(data.get("f43")) is not None else None),
                previous_close=(
                    _float(data.get("f60")) / scale if _float(data.get("f60")) is not None else None
                ),
                change=(_float(data.get("f169")) / scale if _float(data.get("f169")) is not None else None),
                change_pct=(
                    _float(data.get("f170")) / 10_000 if _float(data.get("f170")) is not None else None
                ),
                open_price=None,
                high=None,
                low=None,
                volume=_float(data.get("f47")),
                amount=_float(data.get("f48")),
                quote_time=quote_time,
                source="东方财富",
                source_url=f"https://quote.eastmoney.com/{item.provider}.html",
                fetched_at=now,
            )
            if quote:
                result[item.canonical] = quote
        return result


def _is_stale(quote: Mapping[str, Any], now: datetime, clock: MarketClock) -> tuple[bool, str | None]:
    parsed = _parse_iso_time(str(quote.get("quote_time") or ""))
    if parsed is None:
        return True, "行情源未提供时间"
    if parsed.date() < now.date():
        return True, f"行情时间不是今天（{parsed.date().isoformat()}）"
    if clock.state == "trading":
        age = (now - parsed).total_seconds()
        if age > 180:
            minutes = max(1, int(age // 60))
            return True, f"行情已 {minutes} 分钟未更新"
    return False, None


def default_symbols(holdings: Iterable[str], watchlist: Iterable[str]) -> list[str]:
    """Ledger symbols plus the three headline indexes, deduplicated, order-stable."""

    seen: set[str] = set()
    ordered: list[str] = []
    for raw in [*holdings, *watchlist, "sh000001", "sz399001", "sz399006"]:
        try:
            canonical = normalize_symbol(str(raw)).canonical
        except QuoteInputError:
            continue
        if canonical not in seen:
            seen.add(canonical)
            ordered.append(canonical)
    return ordered
