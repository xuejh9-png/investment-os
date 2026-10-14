from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from investment_os.data.providers.base import QuoteProvider
from investment_os.data.providers.offline_provider import OfflineQuoteProvider
from investment_os.storage.repository import Repository


def refresh_quotes(
    repo: Repository,
    instruments: Iterable[dict[str, str]],
    provider: QuoteProvider,
    *,
    offline_fixture: Path | str | None = None,
    allow_offline_fallback: bool = True,
) -> dict[str, object]:
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    written = 0
    failures: list[str] = []
    fallback_symbols: list[str] = []
    latest_data_date: str | None = None
    fallback = OfflineQuoteProvider(offline_fixture) if offline_fixture else None
    for instrument in instruments:
        symbol = instrument["symbol"]
        try:
            quote = provider.fetch_latest(symbol, instrument.get("asset_type", "stock"))
        except Exception as exc:
            failures.append(f"{symbol}: {exc}")
            if not allow_offline_fallback or fallback is None:
                continue
            try:
                quote = fallback.fetch_latest(symbol, instrument.get("asset_type", "stock"))
                fallback_symbols.append(symbol)
            except Exception as fallback_exc:
                failures.append(f"{symbol} 离线回退失败: {fallback_exc}")
                continue
        payload = quote.as_dict()
        payload["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        repo.upsert_quote(payload)
        written += 1
        latest_data_date = max(latest_data_date or quote.data_date, quote.data_date)
    if failures and written == 0:
        status = "failed"
    elif failures or fallback_symbols:
        status = "partial"
    else:
        status = "success"
    message_parts = failures.copy()
    if fallback_symbols:
        message_parts.append(f"离线演示回退: {', '.join(fallback_symbols)}")
    repo.add_job_run(
        job_name="refresh_quotes",
        provider=provider.name,
        started_at=started_at,
        finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        status=status,
        data_date=latest_data_date,
        rows_written=written,
        message="; ".join(message_parts) or "完成",
    )
    return {
        "status": status,
        "rows_written": written,
        "failures": failures,
        "fallback_symbols": fallback_symbols,
        "data_date": latest_data_date,
    }

