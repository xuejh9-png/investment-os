from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = "1"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    account_type TEXT NOT NULL CHECK(account_type IN ('brokerage','bank','cash')),
    currency TEXT NOT NULL DEFAULT 'CNY',
    opening_cash REAL,
    opening_as_of TEXT,
    cash_verified INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT NOT NULL UNIQUE,
    occurred_at TEXT NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    type TEXT NOT NULL CHECK(type IN (
      'BUY','SELL','FEE','DIVIDEND','DEPOSIT','WITHDRAWAL','TRANSFER_IN','TRANSFER_OUT'
    )),
    symbol TEXT,
    name TEXT,
    market TEXT,
    quantity REAL,
    price REAL,
    amount REAL,
    fee REAL NOT NULL DEFAULT 0,
    tax REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'CNY',
    transfer_ref TEXT,
    source TEXT NOT NULL DEFAULT 'manual',
    note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_transactions_account_date
  ON transactions(account_id, occurred_at);

CREATE TABLE IF NOT EXISTS position_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    symbol TEXT NOT NULL,
    name TEXT NOT NULL,
    market TEXT NOT NULL,
    quantity REAL NOT NULL,
    market_value REAL,
    floating_pnl REAL,
    average_cost REAL,
    currency TEXT NOT NULL DEFAULT 'CNY',
    observed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    UNIQUE(account_id, symbol, observed_at)
);

CREATE TABLE IF NOT EXISTS quotes_daily (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    data_date TEXT NOT NULL,
    close REAL NOT NULL CHECK(close > 0),
    previous_close REAL,
    currency TEXT NOT NULL DEFAULT 'CNY',
    source TEXT NOT NULL,
    source_url TEXT,
    fetched_at TEXT NOT NULL,
    validation_status TEXT NOT NULL DEFAULT 'unverified',
    UNIQUE(symbol, data_date, source)
);

CREATE TABLE IF NOT EXISTS watchlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    market TEXT NOT NULL DEFAULT 'CN',
    asset_type TEXT NOT NULL DEFAULT 'stock',
    theme TEXT,
    priority TEXT NOT NULL DEFAULT 'normal',
    status TEXT NOT NULL DEFAULT 'watching',
    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS research_theses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    version INTEGER NOT NULL,
    thesis TEXT NOT NULL,
    valuation_method TEXT,
    bear_case TEXT,
    base_case TEXT,
    bull_case TEXT,
    catalysts TEXT,
    risks TEXT,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    questions TEXT,
    invalidation_conditions TEXT,
    next_review_date TEXT,
    fact_inference_assumption TEXT NOT NULL DEFAULT '假设',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(symbol, version)
);

CREATE TABLE IF NOT EXISTS disclosures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    source TEXT NOT NULL,
    source_url TEXT NOT NULL,
    local_path TEXT,
    content TEXT,
    file_hash TEXT,
    importance TEXT NOT NULL DEFAULT 'normal',
    validation_status TEXT NOT NULL DEFAULT 'unverified',
    acknowledged INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    symbol TEXT,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    basis_json TEXT NOT NULL DEFAULT '{}',
    triggered_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unread',
    source_ref TEXT
);

CREATE TABLE IF NOT EXISTS ai_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    disclosure_id INTEGER REFERENCES disclosures(id),
    run_type TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    output_json TEXT,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_cny REAL NOT NULL DEFAULT 0,
    duration_ms INTEGER,
    retry_count INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS job_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_name TEXT NOT NULL,
    provider TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    data_date TEXT,
    rows_written INTEGER NOT NULL DEFAULT 0,
    message TEXT
);

CREATE TABLE IF NOT EXISTS nav_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_scope TEXT NOT NULL,
    data_date TEXT NOT NULL,
    nav REAL NOT NULL CHECK(nav >= 0),
    external_flow REAL NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    UNIQUE(account_scope, data_date)
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize(path: Path | str) -> None:
    with connect(path) as connection:
        connection.executescript(SCHEMA)
        connection.execute(
            "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('schema_version', ?)",
            (SCHEMA_VERSION,),
        )


@contextmanager
def db_session(path: Path | str) -> Iterator[sqlite3.Connection]:
    connection = connect(path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

