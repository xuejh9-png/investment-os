from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QuoteResult:
    symbol: str
    market: str
    data_date: str
    close: float
    previous_close: float | None
    currency: str
    source: str
    source_url: str | None
    validation_status: str

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class QuoteProvider(ABC):
    name: str

    @abstractmethod
    def fetch_latest(self, symbol: str, asset_type: str = "stock") -> QuoteResult:
        raise NotImplementedError

