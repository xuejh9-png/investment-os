from __future__ import annotations

import csv
from pathlib import Path

from investment_os.data.providers.base import QuoteProvider, QuoteResult


class OfflineQuoteProvider(QuoteProvider):
    name = "offline_demo_fixture"

    def __init__(self, fixture_path: Path | str):
        self.fixture_path = Path(fixture_path)

    def fetch_latest(self, symbol: str, asset_type: str = "stock") -> QuoteResult:
        with self.fixture_path.open(encoding="utf-8-sig", newline="") as handle:
            rows = [row for row in csv.DictReader(handle) if row["symbol"] == symbol]
        if not rows:
            raise LookupError(f"离线样例不包含 {symbol}")
        row = sorted(rows, key=lambda item: item["data_date"])[-1]
        return QuoteResult(
            symbol=symbol,
            market=row["market"],
            data_date=row["data_date"],
            close=float(row["close"]),
            previous_close=float(row["previous_close"]) if row.get("previous_close") else None,
            currency=row["currency"],
            source=self.name,
            source_url=None,
            validation_status="demo_fixture_not_market_data",
        )

