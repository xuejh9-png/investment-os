"""Point-in-time store: fundamentals, unadjusted bars, trading calendar.

The five rules below are the entire reason this module exists. They are enforced here,
not in the callers, so a new data source cannot accidentally bypass them:

1. A fact becomes usable on the **first trading day after** its announcement date.
   Announcing on day T does not make a number usable in a T-close signal.
2. A missing number is stored as ``NULL``. Zero is never used for "unknown", because
   zero is a legitimate value for profit, debt and cash flow.
3. A changed value creates a **new version**. The old row is kept and marked
   ``superseded_by`` so any historical report can be reproduced.
4. If a value changed without a published revision date, the new version is usable only
   from the moment we observed it, and ``date_confidence`` says ``conservative`` — a
   backtest cannot see it early.
5. Bars are **unadjusted** and suspended sessions are kept (``tradestatus=0`` with a
   NULL close). Adjusted and unadjusted prices in one table is how PIT valuations
   silently break.

Schema is additive and independent of the price-only tables in ``research/store.py``.
"""

from __future__ import annotations

import bisect
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

from investment_os.research.paths import pit_db_path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pit_securities (
    symbol      TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    exchange    TEXT NOT NULL,
    board       TEXT NOT NULL,
    ipo_date    TEXT,
    out_date    TEXT,
    is_delisted INTEGER NOT NULL,
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pit_bars (
    symbol      TEXT NOT NULL,
    date        TEXT NOT NULL,
    close       REAL,
    volume      REAL,
    amount      REAL,
    tradestatus INTEGER,
    is_st       INTEGER,
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (symbol, date)
);
CREATE INDEX IF NOT EXISTS idx_pit_bars_date ON pit_bars(date);

CREATE TABLE IF NOT EXISTS pit_facts (
    symbol          TEXT NOT NULL,
    period_end      TEXT NOT NULL,
    field           TEXT NOT NULL,
    value           REAL,
    unit            TEXT NOT NULL,
    announced_at    TEXT,
    available_from  TEXT NOT NULL,
    date_confidence TEXT NOT NULL,
    version         INTEGER NOT NULL,
    superseded_by   INTEGER,
    observed_at     TEXT NOT NULL,
    source          TEXT NOT NULL,
    batch           TEXT NOT NULL,
    PRIMARY KEY (symbol, period_end, field, version)
);
CREATE INDEX IF NOT EXISTS idx_pit_facts_asof
    ON pit_facts(symbol, available_from, field, version);

CREATE TABLE IF NOT EXISTS pit_batches (
    batch       TEXT PRIMARY KEY,
    started_at  TEXT NOT NULL,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pit_notes (
    batch   TEXT NOT NULL,
    topic   TEXT NOT NULL,
    body    TEXT NOT NULL,
    PRIMARY KEY (batch, topic)
);
"""

#: ``announced_at`` present but the vendor published nothing about later revisions.
CONFIDENCE_EXACT = "exact"
#: No announcement date at all: usable only after a conservative lag.
CONFIDENCE_ESTIMATED = "estimated"
#: Usable from the day we first saw the value (vendor revised without a notice date).
CONFIDENCE_CONSERVATIVE = "conservative"

#: Annual reports of Chinese A-share issuers are due by 30 April; quarterly filings by
#: the end of the following month. When a vendor gives no announcement date, the only
#: defensible assumption is the statutory deadline — never the period end date.
_FALLBACK_LAG_DAYS = {"Q4": 121, "Q1": 30, "Q2": 62, "Q3": 31}


def next_trading_day(calendar: Sequence[str], day: str) -> str | None:
    """First trading day strictly after ``day``.

    ``calendar`` must be sorted ISO dates. Returns ``None`` when the calendar does not
    reach far enough — callers must treat that as "cannot date this fact", not as "today".
    """
    idx = bisect.bisect_right(calendar, day)
    if idx >= len(calendar):
        return None
    return calendar[idx]


def conservative_release_date(period_end: str) -> str:
    """Statutory filing deadline used when the vendor has no announcement date."""
    month = int(period_end[5:7])
    quarter = {3: "Q1", 6: "Q2", 9: "Q3", 12: "Q4"}.get(month)
    if quarter is None:
        return period_end
    from datetime import date, timedelta

    year, mon, day = (int(part) for part in period_end.split("-"))
    return (date(year, mon, day) + timedelta(days=_FALLBACK_LAG_DAYS[quarter])).isoformat()


class PitStore:
    """One connection per call, so ingestion threads never share a handle."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else pit_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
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

    # ------------------------------------------------------------- securities
    def upsert_securities(self, rows: list[dict], source: str, fetched_at: str) -> int:
        if not rows:
            return 0
        payload = [
            (
                r["symbol"], r["name"], r["exchange"], r["board"],
                r.get("ipo_date"), r.get("out_date"),
                1 if r.get("is_delisted") else 0, source, fetched_at,
            )
            for r in rows
        ]
        with self.connect() as con:
            con.executemany(
                """INSERT INTO pit_securities
                     (symbol,name,exchange,board,ipo_date,out_date,is_delisted,source,fetched_at)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(symbol) DO UPDATE SET
                     name=excluded.name, board=excluded.board,
                     ipo_date=excluded.ipo_date, out_date=excluded.out_date,
                     is_delisted=excluded.is_delisted,
                     source=excluded.source, fetched_at=excluded.fetched_at""",
                payload,
            )
        return len(payload)

    def load_securities(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM pit_securities ORDER BY symbol"
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------- bars
    def upsert_bars(self, symbol: str, bars: list[dict], source: str, fetched_at: str) -> int:
        if not bars:
            return 0
        payload = [
            (
                symbol, b["date"], b.get("close"), b.get("volume"), b.get("amount"),
                b.get("tradestatus"), b.get("is_st"), source, fetched_at,
            )
            for b in bars
        ]
        with self.connect() as con:
            con.executemany(
                """INSERT INTO pit_bars
                     (symbol,date,close,volume,amount,tradestatus,is_st,source,fetched_at)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(symbol,date) DO UPDATE SET
                     close=excluded.close, volume=excluded.volume, amount=excluded.amount,
                     tradestatus=excluded.tradestatus, is_st=excluded.is_st,
                     source=excluded.source, fetched_at=excluded.fetched_at""",
                payload,
            )
        return len(payload)

    def trading_calendar(self, symbol: str = "sh.000300") -> list[str]:
        """Trading days taken from an index series — never from the system clock."""
        with self.connect() as con:
            rows = con.execute(
                "SELECT date FROM pit_bars WHERE symbol=? AND close IS NOT NULL ORDER BY date",
                (symbol,),
            ).fetchall()
        return [r["date"] for r in rows]

    # ------------------------------------------------------------------ facts
    def upsert_facts(
        self,
        symbol: str,
        facts: list[dict],
        *,
        calendar: Sequence[str],
        source: str,
        observed_at: str,
        batch: str,
    ) -> dict[str, int]:
        """Insert facts honouring the PIT rules; returns per-outcome counts.

        ``facts`` items: ``period_end``, ``field``, ``value`` (float | None), ``unit``,
        optional ``announced_at``.
        """
        counts = {"inserted": 0, "revised": 0, "unchanged": 0, "undated": 0}
        if not facts:
            return counts
        with self.connect() as con:
            for fact in facts:
                outcome = self._upsert_one(
                    con, symbol, fact, calendar, source, observed_at, batch
                )
                counts[outcome] += 1
        return counts

    def _upsert_one(
        self,
        con: sqlite3.Connection,
        symbol: str,
        fact: dict,
        calendar: Sequence[str],
        source: str,
        observed_at: str,
        batch: str,
    ) -> str:
        period_end = fact["period_end"]
        field = fact["field"]
        value = fact.get("value")
        announced_at = fact.get("announced_at") or None

        latest = con.execute(
            """SELECT version, value, announced_at, available_from, date_confidence
                 FROM pit_facts
                WHERE symbol=? AND period_end=? AND field=?
                ORDER BY version DESC LIMIT 1""",
            (symbol, period_end, field),
        ).fetchone()

        if announced_at:
            usable = next_trading_day(calendar, announced_at)
            confidence = CONFIDENCE_EXACT
        else:
            usable = next_trading_day(calendar, conservative_release_date(period_end))
            confidence = CONFIDENCE_ESTIMATED
        if usable is None:
            # Calendar does not reach that far: the fact cannot be dated, so it must not
            # be silently treated as available. Record it as unusable-late.
            usable = observed_at
            confidence = CONFIDENCE_CONSERVATIVE
        counts_as_undated = confidence != CONFIDENCE_EXACT

        if latest is None:
            con.execute(
                """INSERT INTO pit_facts
                     (symbol,period_end,field,value,unit,announced_at,available_from,
                      date_confidence,version,superseded_by,observed_at,source,batch)
                   VALUES(?,?,?,?,?,?,?,?,1,NULL,?,?,?)""",
                (symbol, period_end, field, value, fact["unit"], announced_at,
                 usable, confidence, observed_at, source, batch),
            )
            return "undated" if counts_as_undated else "inserted"

        same_value = (latest["value"] is None and value is None) or (
            latest["value"] is not None and value is not None
            and abs(float(latest["value"]) - float(value)) <= 1e-9 * max(1.0, abs(float(value)))
        )
        if same_value and latest["announced_at"] == announced_at:
            return "unchanged"

        next_version = int(latest["version"]) + 1
        if same_value:
            # Announcement date changed but value did not: keep the later availability so
            # nothing becomes visible earlier than it used to be.
            usable = max(usable, latest["available_from"])
            confidence = CONFIDENCE_CONSERVATIVE
        elif latest["announced_at"] == announced_at:
            # Same filing, different number: the vendor overwrote it without a notice date.
            usable = max(usable, observed_at)
            confidence = CONFIDENCE_CONSERVATIVE
        else:
            usable = max(usable, latest["available_from"])

        con.execute(
            "UPDATE pit_facts SET superseded_by=? WHERE symbol=? AND period_end=? AND field=? AND version=?",
            (next_version, symbol, period_end, field, latest["version"]),
        )
        con.execute(
            """INSERT INTO pit_facts
                 (symbol,period_end,field,value,unit,announced_at,available_from,
                  date_confidence,version,superseded_by,observed_at,source,batch)
               VALUES(?,?,?,?,?,?,?,?,?,NULL,?,?,?)""",
            (symbol, period_end, field, value, fact["unit"], announced_at,
             usable, confidence, next_version, observed_at, source, batch),
        )
        return "revised"

    def facts_as_of(
        self, symbol: str, as_of: str, *, period_not_after: str | None = None
    ) -> dict[str, dict[str, Any]]:
        """Latest *known* value per field at ``as_of``.

        Two things are ranked, and the order matters: the newest reporting period wins,
        and within that period the newest version. Ranking by version alone would let a
        revision of an old quarter outrank a fresh quarter.

        ``period_not_after`` drops reporting periods that start after a given date. The
        filter is applied **before** ranking, so a delisted ticker falls back to its last
        valid year instead of losing the field entirely.
        """
        with self.connect() as con:
            rows = con.execute(
                """SELECT field, value, unit, period_end, announced_at, available_from,
                          date_confidence, version, source
                     FROM (
                           SELECT f.*, ROW_NUMBER() OVER (
                                      PARTITION BY field
                                      ORDER BY period_end DESC, version DESC
                                  ) AS rn
                             FROM pit_facts f
                            WHERE symbol=? AND available_from <= ?
                              AND (? IS NULL OR period_end <= ?)
                     )
                    WHERE rn = 1""",
                (symbol, as_of, period_not_after, period_not_after),
            ).fetchall()
        return {r["field"]: dict(r) for r in rows}

    def tradable_facts_as_of(self, symbol: str, as_of: str) -> dict[str, dict[str, Any]]:
        """Facts a **tradable** A-share listing could have shown on ``as_of``.

        BaoStock keeps serving fundamentals for delisted tickers, sourced from their NEEQ
        (三板) filings. ``facts_as_of`` answers "what did we know", which is the right
        question for an audit; a screen that proposes a trade must additionally drop any
        period that starts after the listing ended. Bars already stop on ``out_date``;
        without this guard the facts do not.
        """
        with self.connect() as con:
            row = con.execute(
                "SELECT out_date FROM pit_securities WHERE symbol=?", (symbol,)
            ).fetchone()
        out_date = row["out_date"] if row else None
        return self.facts_as_of(symbol, as_of, period_not_after=out_date)

    def fact_history(self, symbol: str, period_end: str, field: str) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                """SELECT version, value, announced_at, available_from, date_confidence,
                          superseded_by, observed_at, source
                     FROM pit_facts
                    WHERE symbol=? AND period_end=? AND field=? ORDER BY version""",
                (symbol, period_end, field),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_batch(self, batch: str, started_at: str, payload: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO pit_batches(batch,started_at,payload) VALUES(?,?,?)",
                (batch, started_at, payload),
            )

    def note(self, batch: str, topic: str, body: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO pit_notes(batch,topic,body) VALUES(?,?,?)",
                (batch, topic, body),
            )

    # ------------------------------------------------------------------ stats
    def stats(self) -> dict[str, Any]:
        with self.connect() as con:
            sec = con.execute(
                "SELECT COUNT(*) n, SUM(is_delisted) delisted FROM pit_securities"
            ).fetchone()
            bars = con.execute(
                "SELECT COUNT(*) n, COUNT(DISTINCT symbol) s, MIN(date) a, MAX(date) b FROM pit_bars"
            ).fetchone()
            facts = con.execute(
                """SELECT COUNT(*) n, COUNT(DISTINCT symbol) s, COUNT(DISTINCT period_end) p,
                          SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END) nulls,
                          SUM(CASE WHEN announced_at IS NULL THEN 1 ELSE 0 END) undated
                     FROM pit_facts WHERE superseded_by IS NULL"""
            ).fetchone()
        return {
            "securities": dict(sec),
            "bars": dict(bars),
            "facts": dict(facts),
        }
