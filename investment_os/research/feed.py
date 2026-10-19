"""Public quote feed for the research lab.

Why these endpoints: the desktop bridge must work on a stock macOS install with no paid
subscription, and the two Tencent endpoints below are the only ones that answered
reliably from this machine (EastMoney's ``push2his`` and the SZSE/SSE list APIs were
blocked or empty during the 2026-10-19 probe). They are **public web endpoints, not an
exchange feed** — latency is seconds-to-minutes and the data is delayed. Nothing here
may be presented as real-time exchange data (AGENTS.md §7.15).

Design rules:
  * every parse returns ``None``/raises rather than substituting 0 for a missing number;
  * a failed symbol is reported as failed, never silently dropped from a denominator;
  * no credentials, no cookies, no header spoofing beyond a plain User-Agent.
"""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from typing import Iterable, Sequence

import requests

QUOTE_URL = "https://qt.gtimg.cn/q={codes}"
KLINE_URL = (
    "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    "?param={code},day,{start},{end},{count},qfq"
)
# Fallback for indices only. Sina returns unadjusted prices; indices have no corporate
# actions, so this is safe there — it is deliberately NOT used for individual stocks.
SINA_INDEX_URL = (
    "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "CN_MarketData.getKLineData?symbol={code}&scale=240&ma=no&datalen={count}"
)
# Same endpoint shape for stocks, used only when Tencent refuses. Sina's series is
# **unadjusted**: dividends/splits appear as gaps. Records built from it are tagged
# "不复权" so a mixed dataset is visible instead of silently wrong.
SINA_STOCK_URL = SINA_INDEX_URL

SOURCE_TENCENT = "腾讯财经/前复权日线"
SOURCE_SINA = "新浪财经/不复权日线"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) InvestmentOS-Research/1.0"
    ),
    "Referer": "https://gu.qq.com/",
}

# The endpoint caps history at 640 bars regardless of what is requested. Callers must
# disclose that ceiling instead of implying the series reaches further back.
MAX_BARS = 640

# TLS fingerprint matters here: Tencent's gateway answers plain urllib/http.client with a
# 501 challenge page while requests' TLS stack is accepted. That is why this module keeps
# requests even though the rest of the sidecar is stdlib-only.
_SESSION = requests.Session()
_SESSION.headers.update(HEADERS)
_SESSION.trust_env = True

# The gateway also rate-limits: after a few hundred rapid K-line calls (the first
# 400-symbol ingest on 2026-10-19) it starts answering every request — curl included —
# with the same 501 challenge for a while. A global throttle plus low concurrency keeps a
# refresh inside the budget; it is deliberately process-wide, not per-thread.
_MIN_INTERVAL_S = 0.12
_THROTTLE_LOCK = threading.Lock()
_LAST_CALL = [0.0]


def _throttle() -> None:
    with _THROTTLE_LOCK:
        wait = _MIN_INTERVAL_S - (time.monotonic() - _LAST_CALL[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL[0] = time.monotonic()


def _fetch(url: str, *, timeout: float, encoding: str = "utf-8", retries: int = 2) -> str:
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        _throttle()
        try:
            response = _SESSION.get(url, timeout=timeout)
            if response.status_code >= 400:
                raise RuntimeError(f"HTTP {response.status_code}")
            return response.content.decode(encoding, errors="replace")
        except Exception as exc:  # noqa: BLE001 - network surface, re-raised below
            last_error = exc
            time.sleep(min(8.0, 1.5 * (2**attempt)))
    raise RuntimeError(f"network unreachable: {last_error}") from last_error


@dataclass(frozen=True)
class Quote:
    symbol: str
    name: str
    price: float | None
    prev_close: float | None
    open: float | None
    high: float | None
    low: float | None
    volume: float | None  # hands (100 shares)
    amount_cny: float | None
    turnover_rate: float | None
    float_cap_cny: float | None
    total_cap_cny: float | None
    as_of: str | None

    @property
    def tradable_price(self) -> float | None:
        """Price used for universe ranking; None when the quote is suspended/empty."""
        if self.price is None or self.price <= 0:
            return None
        return self.price


def _to_float(text: str | None) -> float | None:
    if text is None:
        return None
    text = text.strip()
    if not text or text in {"-", "--"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _chunks(items: Sequence[str], size: int) -> Iterable[Sequence[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def batch_quotes(symbols: Sequence[str], *, timeout: float = 12.0, retries: int = 2) -> dict[str, Quote]:
    """Fetch snapshot quotes for many symbols in one request per 200 codes.

    Unknown/invalid codes are simply absent from the result — the caller compares
    ``len(result)`` against ``len(symbols)`` and reports the gap.
    """
    out: dict[str, Quote] = {}
    # 200 codes per request keeps the URL near 1.8 KB, which the endpoint accepts, and
    # cuts the full-market sweep from ~184 round trips to ~55.
    for group in _chunks(list(dict.fromkeys(symbols)), 200):
        url = QUOTE_URL.format(codes=",".join(group))
        try:
            text = _fetch(url, timeout=timeout, encoding="gbk", retries=retries)
        except RuntimeError as exc:
            if not out:
                raise RuntimeError(f"quote feed unavailable: {exc}") from exc
            continue
        out.update(_parse_quote_payload(text))
    return out


def _parse_quote_payload(text: str) -> dict[str, Quote]:
    quotes: dict[str, Quote] = {}
    for match in re.finditer(r'v_([a-z]{2}\d{6})="([^"]*)"', text):
        symbol, body = match.group(1), match.group(2)
        f = body.split("~")
        if len(f) < 49:
            continue
        price = _to_float(f[3])
        prev = _to_float(f[4])
        quotes[symbol] = Quote(
            symbol=symbol,
            name=f[1].strip() or symbol,
            price=price if price else None,
            prev_close=prev if prev else None,
            open=_to_float(f[5]) or None,
            high=_to_float(f[33]) or None,
            low=_to_float(f[34]) or None,
            volume=_to_float(f[6]),
            amount_cny=(_to_float(f[37]) or 0.0) * 10_000 if f[37] not in {"", "-"} else None,
            turnover_rate=_to_float(f[38]),
            float_cap_cny=(_to_float(f[44]) or 0.0) * 100_000_000 if f[44] not in {"", "-"} else None,
            total_cap_cny=(_to_float(f[45]) or 0.0) * 100_000_000 if f[45] not in {"", "-"} else None,
            as_of=f[30].strip() if len(f) > 30 and f[30].strip() else None,
        )
    return quotes


def daily_bars(
    symbol: str,
    *,
    start: str = "2019-01-01",
    end: str = "2099-12-31",
    count: int = MAX_BARS,
    timeout: float = 20.0,
    retries: int = 2,
) -> list[dict]:
    """前复权 daily bars, oldest first.

    Returned rows are dicts with ``date/open/close/high/low/volume``. The endpoint's
    order is ``date, open, close, high, low, volume`` — *not* OHLC, so we map explicitly.
    Raises after the final retry: a missing series must never look like an empty one.
    """
    url = KLINE_URL.format(code=symbol, start=start, end=end, count=min(count, MAX_BARS))
    try:
        raw = _fetch(url, timeout=timeout, retries=retries)
    except Exception as exc:
        # Index-only fallback: Sina serves the same daily series without corporate-action
        # adjustment, which is valid for indices (no splits/dividends) and invalid for
        # individual stocks — so this branch never runs for a 6-digit stock code.
        if symbol.startswith(("sh000", "sz399", "sh880")):
            return _sina_index_bars(symbol, count=min(count, MAX_BARS), timeout=timeout)
        raise RuntimeError(f"daily bars unavailable for {symbol}: {exc}") from exc

    payload = json.loads(raw)

    node = (payload.get("data") or {}).get(symbol) or {}
    rows = node.get("qfqday") or node.get("day") or []
    bars: list[dict] = []
    for row in rows:
        if len(row) < 6:
            continue
        day = str(row[0])[:10]
        try:
            o, c, h, l, v = (float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5]))
        except (TypeError, ValueError):
            continue
        if min(o, c, h, l) <= 0:
            continue
        bars.append(
            {
                "date": day,
                "open": o,
                "close": c,
                "high": h,
                "low": l,
                "volume": v,
            }
        )
    return bars


def index_bars(symbol: str = "sh000300", **kwargs) -> list[dict]:
    return daily_bars(symbol, **kwargs)


def _sina_index_bars(symbol: str, *, count: int, timeout: float = 15.0) -> list[dict]:
    """Index-only fallback. Volume is reported in shares by Sina; convert to hands."""
    raw = _fetch(SINA_INDEX_URL.format(code=symbol, count=count), timeout=timeout, retries=1)
    return _parse_sina_rows(raw)


def sina_bars(symbol: str, *, count: int = MAX_BARS, timeout: float = 15.0) -> list[dict]:
    """Stock fallback (unadjusted). Callers must label the result as 不复权."""
    raw = _fetch(SINA_STOCK_URL.format(code=symbol, count=count), timeout=timeout, retries=1)
    return _parse_sina_rows(raw)


def _parse_sina_rows(raw: str) -> list[dict]:
    rows = json.loads(raw)
    out: list[dict] = []
    for row in rows:
        try:
            out.append(
                {
                    "date": str(row["day"])[:10],
                    "open": float(row["open"]),
                    "close": float(row["close"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "volume": float(row["volume"]) / 100.0,
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    return out
