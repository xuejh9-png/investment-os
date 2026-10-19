"""Research SQLite store — separate file, separate schema, no ledger coupling.

The file lives at ``$APP_DATA_DIR/research/research.db``. It is intentionally
rebuildable: dropping it costs a re-download, never a re-entry of trades. No table here
is joined with ``investment_os.db``; the two databases never share a connection.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from investment_os.research.paths import research_db_path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    symbol      TEXT NOT NULL,
    date        TEXT NOT NULL,
    open        REAL NOT NULL,
    high        REAL NOT NULL,
    low         REAL NOT NULL,
    close       REAL NOT NULL,
    volume      REAL NOT NULL,
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (symbol, date)
);
CREATE INDEX IF NOT EXISTS idx_bars_date ON bars(date);

CREATE TABLE IF NOT EXISTS universe (
    as_of      TEXT NOT NULL,
    symbol     TEXT NOT NULL,
    name       TEXT NOT NULL,
    amount_cny REAL,
    rank       INTEGER NOT NULL,
    source     TEXT NOT NULL,
    PRIMARY KEY (as_of, symbol)
);

CREATE TABLE IF NOT EXISTS datasets (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    start_date  TEXT,
    end_date    TEXT,
    symbols     INTEGER NOT NULL,
    rows        INTEGER NOT NULL,
    source      TEXT NOT NULL,
    note        TEXT,
    payload     TEXT
);

CREATE TABLE IF NOT EXISTS experiments (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    strategy    TEXT NOT NULL,
    params      TEXT NOT NULL,
    dataset_id  TEXT NOT NULL,
    status      TEXT NOT NULL,
    metrics     TEXT NOT NULL,
    report_path TEXT
);

CREATE TABLE IF NOT EXISTS candidates (
    as_of      TEXT NOT NULL,
    symbol     TEXT NOT NULL,
    score      REAL NOT NULL,
    payload    TEXT NOT NULL,
    PRIMARY KEY (as_of, symbol)
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class ResearchStore:
    """Thin wrapper; one connection per call so threads never share a handle."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else research_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self.connect() as con:
            con.executescript(_SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(str(self.path), timeout=15.0)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            yield con
            con.commit()
        finally:
            con.close()

    # ------------------------------------------------------------------ bars
    def upsert_bars(self, symbol: str, bars: list[dict], source: str, fetched_at: str) -> int:
        if not bars:
            return 0
        rows = [
            (symbol, b["date"], b["open"], b["high"], b["low"], b["close"], b["volume"], source, fetched_at)
            for b in bars
        ]
        with self.connect() as con:
            con.executemany(
                """INSERT INTO bars(symbol,date,open,high,low,close,volume,source,fetched_at)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(symbol,date) DO UPDATE SET
                     open=excluded.open, high=excluded.high, low=excluded.low,
                     close=excluded.close, volume=excluded.volume,
                     source=excluded.source, fetched_at=excluded.fetched_at""",
                rows,
            )
        return len(rows)

    def load_bars(
        self,
        symbols: list[str] | None = None,
        *,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, list[dict]]:
        clauses, params = [], []
        if symbols:
            clauses.append(f"symbol IN ({','.join('?' * len(symbols))})")
            params.extend(symbols)
        if start:
            clauses.append("date >= ?")
            params.append(start)
        if end:
            clauses.append("date <= ?")
            params.append(end)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as con:
            rows = con.execute(
                f"SELECT symbol,date,open,high,low,close,volume FROM bars {where} ORDER BY symbol,date",
                params,
            ).fetchall()
        out: dict[str, list[dict]] = {}
        for row in rows:
            out.setdefault(row["symbol"], []).append(
                {
                    "date": row["date"],
                    "open": row["open"],
                    "high": row["high"],
                    "low": row["low"],
                    "close": row["close"],
                    "volume": row["volume"],
                }
            )
        return out

    def bar_stats(self) -> dict[str, Any]:
        with self.connect() as con:
            row = con.execute(
                "SELECT COUNT(*) AS rows, COUNT(DISTINCT symbol) AS symbols, MIN(date) AS start, MAX(date) AS end FROM bars"
            ).fetchone()
        return dict(row)

    def symbol_has_source(self, symbol: str, marker: str) -> bool:
        """True when this symbol already holds rows from a source containing ``marker``."""
        with self.connect() as con:
            row = con.execute(
                "SELECT 1 FROM bars WHERE symbol=? AND source LIKE ? LIMIT 1",
                (symbol, f"%{marker}%"),
            ).fetchone()
        return row is not None

    # -------------------------------------------------------------- universe
    def save_universe(self, as_of: str, rows: list[dict], source: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM universe WHERE as_of = ?", (as_of,))
            con.executemany(
                "INSERT INTO universe(as_of,symbol,name,amount_cny,rank,source) VALUES(?,?,?,?,?,?)",
                [(as_of, r["symbol"], r["name"], r.get("amount_cny"), r["rank"], source) for r in rows],
            )

    def load_universe(self, as_of: str | None = None) -> list[dict]:
        with self.connect() as con:
            if as_of is None:
                row = con.execute("SELECT MAX(as_of) AS d FROM universe").fetchone()
                as_of = row["d"] if row else None
            if not as_of:
                return []
            rows = con.execute(
                "SELECT symbol,name,amount_cny,rank,as_of FROM universe WHERE as_of=? ORDER BY rank",
                (as_of,),
            ).fetchall()
        return [dict(r) for r in rows]

    def universe_dates(self) -> list[str]:
        with self.connect() as con:
            rows = con.execute("SELECT as_of FROM universe ORDER BY as_of DESC").fetchall()
        return [r["as_of"] for r in rows]

    # -------------------------------------------------------------- datasets
    def save_dataset(self, dataset: dict) -> None:
        with self.connect() as con:
            con.execute(
                """INSERT INTO datasets(id,created_at,start_date,end_date,symbols,rows,source,note,payload)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                     rows=excluded.rows, payload=excluded.payload, note=excluded.note""",
                (
                    dataset["id"],
                    dataset["created_at"],
                    dataset.get("start_date"),
                    dataset.get("end_date"),
                    dataset["symbols"],
                    dataset["rows"],
                    dataset["source"],
                    dataset.get("note"),
                    json.dumps(dataset.get("payload") or {}, ensure_ascii=False),
                ),
            )

    def load_dataset(self, dataset_id: str | None = None) -> dict | None:
        with self.connect() as con:
            if dataset_id is None:
                row = con.execute("SELECT * FROM datasets ORDER BY created_at DESC LIMIT 1").fetchone()
            else:
                row = con.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["payload"] = json.loads(data["payload"] or "{}")
        return data

    # ----------------------------------------------------------- experiments
    def save_experiment(self, exp: dict) -> None:
        with self.connect() as con:
            con.execute(
                """INSERT INTO experiments(id,created_at,strategy,params,dataset_id,status,metrics,report_path)
                   VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                     status=excluded.status, metrics=excluded.metrics, report_path=excluded.report_path""",
                (
                    exp["id"],
                    exp["created_at"],
                    exp["strategy"],
                    json.dumps(exp["params"], ensure_ascii=False, sort_keys=True),
                    exp["dataset_id"],
                    exp["status"],
                    json.dumps(exp["metrics"], ensure_ascii=False),
                    exp.get("report_path"),
                ),
            )

    def list_experiments(self, limit: int = 20) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM experiments ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["params"] = json.loads(item["params"])
            item["metrics"] = json.loads(item["metrics"])
            out.append(item)
        return out

    def latest_experiment(self, strategy: str | None = None) -> dict | None:
        with self.connect() as con:
            if strategy:
                row = con.execute(
                    "SELECT * FROM experiments WHERE strategy=? ORDER BY created_at DESC LIMIT 1",
                    (strategy,),
                ).fetchone()
            else:
                row = con.execute("SELECT * FROM experiments ORDER BY created_at DESC LIMIT 1").fetchone()
        if not row:
            return None
        item = dict(row)
        item["params"] = json.loads(item["params"])
        item["metrics"] = json.loads(item["metrics"])
        return item

    # ------------------------------------------------------------ candidates
    def save_candidates(self, as_of: str, rows: list[dict]) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM candidates WHERE as_of=?", (as_of,))
            con.executemany(
                "INSERT INTO candidates(as_of,symbol,score,payload) VALUES(?,?,?,?)",
                [
                    (as_of, r["symbol"], r["score"], json.dumps(r, ensure_ascii=False))
                    for r in rows
                ],
            )

    def load_candidates(self, as_of: str | None = None) -> list[dict]:
        with self.connect() as con:
            if as_of is None:
                row = con.execute("SELECT MAX(as_of) AS d FROM candidates").fetchone()
                as_of = row["d"] if row else None
            if not as_of:
                return []
            rows = con.execute(
                "SELECT payload FROM candidates WHERE as_of=? ORDER BY score DESC", (as_of,)
            ).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    def candidate_dates(self) -> list[str]:
        with self.connect() as con:
            rows = con.execute("SELECT DISTINCT as_of FROM candidates ORDER BY as_of DESC").fetchall()
        return [r["as_of"] for r in rows]

    # ------------------------------------------------------------------ meta
    def set_meta(self, key: str, value: Any) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    def get_meta(self, key: str, default: Any = None) -> Any:
        with self.connect() as con:
            row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default
