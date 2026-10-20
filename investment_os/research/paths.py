"""Where research artefacts live.

Deliberately *outside* the ledger directory: ``$APP_DATA_DIR/research/`` is a separate
SQLite file plus JSON reports. Nothing here is allowed to open ``investment_os.db``.

Keeping research data in its own file is what lets the experiment tables be rebuildable
and disposable: deleting the directory costs a re-download, never a re-entry of trades.
"""

from __future__ import annotations

import os
from pathlib import Path

# Resolved locally on purpose: importing ``investment_os.config`` pulls in python-dotenv,
# and the frozen sidecar is kept to stdlib + FastAPI/uvicorn + requests. The default must
# stay identical to config.APP_DATA_DIR — change both places together.
_APP_DATA_DIR = Path(
    os.getenv(
        "INVESTMENT_OS_DATA_DIR",
        Path.home() / "Library" / "Application Support" / "com.investmentos.desktop",
    )
)


def research_dir() -> Path:
    """Root for research data; overridable for tests via ``INVESTMENT_OS_RESEARCH_DIR``."""
    override = os.getenv("INVESTMENT_OS_RESEARCH_DIR")
    root = Path(override) if override else _APP_DATA_DIR / "research"
    root.mkdir(parents=True, exist_ok=True)
    return root


def research_db_path() -> Path:
    return research_dir() / "research.db"


def pit_db_path() -> Path:
    """Point-in-time database.

    A separate file on purpose: the PIT layer has its own schema, its own rebuild cost
    (hours, not minutes) and its own failure mode. Deleting ``pit.db`` must never touch
    the price-only experiments in ``research.db``.
    """
    return research_dir() / "pit.db"


def experiments_dir() -> Path:
    path = research_dir() / "experiments"
    path.mkdir(parents=True, exist_ok=True)
    return path


def datasets_dir() -> Path:
    path = research_dir() / "datasets"
    path.mkdir(parents=True, exist_ok=True)
    return path
