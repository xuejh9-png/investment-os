from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

# Canonical location for *user data*: the real ledger, its backups and its exports.
#
# design-brief-desktop/07 §1 requires the official SQLite file to live under the macOS
# user Application Support directory, and explicitly forbids keeping user data in the
# working directory or inside the app bundle. Every writer (Streamlit, CLI) and the
# desktop read-only bridge must therefore resolve to this one path, so the project never
# grows a second, quietly diverging copy of the ledger.
#
# `INVESTMENT_OS_DATA_DIR` relocates the whole tree (used by tests and by the isolated
# desktop-dev harness); `INVESTMENT_OS_DB` overrides only the ledger file.
APP_DATA_DIR = Path(
    os.getenv(
        "INVESTMENT_OS_DATA_DIR",
        Path.home() / "Library" / "Application Support" / "com.investmentos.desktop",
    )
)


@dataclass(frozen=True)
class Settings:
    database_path: Path = Path(os.getenv("INVESTMENT_OS_DB", APP_DATA_DIR / "data" / "investment_os.db"))
    backups_dir: Path = APP_DATA_DIR / "backups"
    exports_dir: Path = APP_DATA_DIR / "exports"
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

