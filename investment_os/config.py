from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_path: Path = Path(os.getenv("INVESTMENT_OS_DB", ROOT / "data" / "investment_os.db"))
    quote_provider: str = os.getenv("QUOTE_PROVIDER", "akshare")
    quote_stale_after_days: int = int(os.getenv("QUOTE_STALE_AFTER_DAYS", "4"))
    ai_api_key: str = os.getenv("AI_API_KEY", "")
    ai_base_url: str = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    ai_model: str = os.getenv("AI_MODEL", "")
    ai_monthly_budget_cny: float = float(os.getenv("AI_MONTHLY_BUDGET_CNY", "50"))
    ai_input_cny_per_million_tokens: float = float(
        os.getenv("AI_INPUT_CNY_PER_MILLION_TOKENS", "0")
    )
    ai_output_cny_per_million_tokens: float = float(
        os.getenv("AI_OUTPUT_CNY_PER_MILLION_TOKENS", "0")
    )


settings = Settings()

