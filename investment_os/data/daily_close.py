"""Daily close refresh — the write path that closes L-18 / Gate 3.

Why this module exists
----------------------
``quotes_daily`` only ever received rows when somebody ran the Streamlit workspace's
"refresh" button. The desktop app therefore showed a valuation dated 2026-10-09 for ten
days while the market kept trading. Nothing was broken; no job existed.

What it is allowed to do
------------------------
Exactly one thing: **after the Shanghai close on a trading day**, take the closing price
the public quote endpoint is already serving and write it as that day's ``quotes_daily``
row. Everything else stays read-only.

Guards (each one has a regression test):

* refuses to run before 15:10 Asia/Shanghai on a weekday, unless ``force`` is passed;
* accepts only a quote whose own timestamp is **today and after 15:00** — a holiday
  returns the previous session's date, and a 14:07 print is not a close;
* only accepts ``price > 0`` and a non-demo source (re-uses the same guard as the UI);
* writes at most one row per symbol per day (``UNIQUE(symbol, data_date, source)``);
* records a ``job_runs`` row so the UI can say *when* it last really succeeded.

It never invents a price, never writes an index, and never falls back to a fixture. A
failed refresh leaves yesterday's close in place — the honest outcome (PRD §5).
"""

from __future__ import annotations

import threading
import time as _time
from datetime import datetime, time
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

from investment_os.data.intraday import QuoteService
from investment_os.storage.quote_quality import is_demo_source
from investment_os.storage.repository import Repository

CN_TZ = ZoneInfo("Asia/Shanghai")

JOB_NAME = "refresh_daily_closes"
# 15:00 is the closing auction; 15:10 leaves room for the endpoint to settle.
CLOSE_READY = time(15, 10)
# Provider suffix. Kept free of the demo markers so the read guard keeps trusting it.
SOURCE_SUFFIX = "/收盘"


def _iso(value: datetime) -> str:
    return value.astimezone(CN_TZ).isoformat(timespec="seconds")


def refresh_ready(now: datetime) -> tuple[bool, str]:
    """Whether an unattended run may start. Weekends and pre-close are not errors."""
    if now.weekday() >= 5:
        return False, "周末休市，不写日线"
    if now.time() < CLOSE_READY:
        return False, "尚未收盘（15:10 之后才写日线）"
    return True, ""


def _target_symbols(repo: Repository, symbols: Iterable[str] | None) -> list[str]:
    if symbols is not None:
        return [str(symbol) for symbol in symbols]
    # Holdings are a subset of the watchlist in this ledger, and indexes must never be
    # written as if they were holdings. The watchlist is the canonical instrument list.
    return [row["symbol"] for row in repo.list_watchlist()]


def _already_done_today(repo: Repository, today: str) -> bool:
    rows = repo.query(
        "SELECT 1 FROM job_runs WHERE job_name=? AND status='success' AND data_date=? LIMIT 1",
        (JOB_NAME, today),
    )
    return bool(rows)


def refresh_daily_closes(
    repo: Repository,
    *,
    service: QuoteService | None = None,
    now: datetime | None = None,
    symbols: Iterable[str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Fetch today's closes and write them to ``quotes_daily``. Idempotent per day.

    Returns a plain-Chinese summary suitable for the CLI and for ``job_runs.message``.
    """
    moment = (now or datetime.now(CN_TZ)).astimezone(CN_TZ)
    today = moment.date().isoformat()

    if not force:
        ready, reason = refresh_ready(moment)
        if not ready:
            return {"status": "skipped", "reason": reason, "written": 0, "data_date": None}

    wanted = _target_symbols(repo, symbols)
    if not wanted:
        return {"status": "skipped", "reason": "还没有自选/持仓标的", "written": 0, "data_date": None}

    started_at = _iso(moment)
    service = service or QuoteService(now=lambda: moment)
    payload = service.snapshot(wanted, force=True)

    written = 0
    unchanged = 0
    skipped: list[str] = []
    failures: list[str] = []
    dates: list[str] = []

    for quote in payload.get("quotes", []):
        symbol = str(quote.get("symbol") or "")
        quote_time = str(quote.get("quote_time") or "")
        data_date = quote_time[:10]
        price = quote.get("price")
        source = str(quote.get("source") or "")
        if not symbol:
            continue
        if not data_date:
            skipped.append(f"{symbol}: 行情源未给时间")
            continue
        if data_date != today:
            # Holiday, suspension, or a provider that has not rolled over yet. Writing
            # this row would silently back-date a close into today's valuation.
            skipped.append(f"{symbol}: 行情日期是 {data_date}，不是今天")
            continue
        if not isinstance(price, (int, float)) or price <= 0:
            skipped.append(f"{symbol}: 没有有效收盘价")
            continue
        # A "close" must actually be a close. `force` may bypass the local clock gate
        # (clock drift, backfill), never the market's own session boundary: writing a
        # 14:07 print as the day's close would be a fabricated close.
        try:
            quote_moment = datetime.fromisoformat(quote_time)
            if quote_moment.time().replace(tzinfo=None) < time(15, 0):
                skipped.append(f"{symbol}: 行情时间 {quote_time[11:16]} 还没收盘")
                continue
        except ValueError:
            skipped.append(f"{symbol}: 行情时间无法解析")
            continue
        if is_demo_source(source):
            skipped.append(f"{symbol}: 演示源，拒绝写入")
            continue
        row = {
            "symbol": symbol,
            "market": "CN",
            "data_date": data_date,
            "close": float(price),
            "previous_close": quote.get("previous_close"),
            "currency": "CNY",
            "source": f"{source}{SOURCE_SUFFIX}",
            "source_url": quote.get("source_url"),
            "fetched_at": _iso(moment),
            "validation_status": "validated",
        }
        # Re-running must not rewrite an identical row every ten minutes; that would turn
        # a no-op into ledger churn and make "written" meaningless.
        existing = repo.query(
            "SELECT close FROM quotes_daily WHERE symbol=? AND data_date=? AND source=?",
            (symbol, data_date, row["source"]),
        )
        if existing and abs(float(existing[0]["close"]) - row["close"]) < 1e-9:
            unchanged += 1
            dates.append(data_date)
            continue
        if repo.upsert_quote(row):
            written += 1
        else:
            unchanged += 1
        dates.append(data_date)

    for error in payload.get("errors", []):
        label = error.get("symbol") or error.get("provider") or "行情源"
        failures.append(f"{label}: {error.get('reason')}")

    data_date = max(dates) if dates else None
    if failures and written == 0:
        status = "failed"
    elif failures or skipped:
        status = "partial"
    else:
        status = "success"

    parts: list[str] = []
    if failures:
        parts.append("; ".join(failures))
    if skipped:
        parts.append(f"跳过 {len(skipped)} 个标的: " + "; ".join(skipped))
    message = " | ".join(parts) or f"写入 {written} 个标的的收盘价"

    repo.add_job_run(
        job_name=JOB_NAME,
        provider="腾讯/新浪/东方财富（收盘价）",
        started_at=started_at,
        finished_at=_iso(moment),
        status=status,
        data_date=data_date,
        rows_written=written,
        message=message,
    )
    return {
        "status": status,
        "requested": len(wanted),
        "written": written,
        "unchanged": unchanged,
        "skipped": skipped,
        "failures": failures,
        "data_date": data_date,
        "message": message,
    }


def start_daily_refresh(
    repo: Repository,
    *,
    service: QuoteService | None = None,
    clock: Callable[[], datetime] | None = None,
    interval_seconds: int = 600,
    initial_delay_seconds: float = 20.0,
    stop: threading.Event | None = None,
) -> threading.Thread:
    """Start a daemon thread that performs one guarded refresh per trading day.

    Deliberately in-process: Gate 3's "always-on daemon / launchd agent" is a separate,
    explicitly-approved capability. A thread that only exists while the app is open
    cannot outlive the user's intent, and does nothing at all when the app is closed.
    """
    now_fn = clock or (lambda: datetime.now(CN_TZ))
    stop = stop or threading.Event()

    def loop() -> None:
        # Small initial delay so window creation and the first /api/snapshot are not
        # competing with an outbound HTTP request.
        if stop.wait(initial_delay_seconds):
            return
        while not stop.is_set():
            moment = now_fn().astimezone(CN_TZ)
            ready, _ = refresh_ready(moment)
            if ready and not _already_done_today(repo, moment.date().isoformat()):
                try:
                    refresh_daily_closes(repo, service=service, now=moment)
                except Exception:  # noqa: BLE001 - a failed refresh must never kill the bridge
                    pass
            stop.wait(interval_seconds)

    thread = threading.Thread(target=loop, name="daily-close-refresh", daemon=True)
    thread.start()
    return thread
