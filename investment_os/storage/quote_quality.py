"""Quote-provenance guard: a demo/offline price must never become a valuation.

This is the read-boundary half of the R-1 data-trust fix (see
``docs/V3_00_BASELINE.md`` BLOCKER-1). ``quotes_daily`` has no ``is_demo`` column, so the
only available signal is the ``source`` string written by the Provider. Until the schema
carries an explicit flag, that string check IS the safety boundary — which is why it lives
in one place, and why it has a dedicated regression test.

Deliberately stdlib-only: the rule must be unit-testable in the main test environment,
which does not install the desktop (FastAPI) dependency set.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

# A quote row whose source contains any of these markers is demo/offline data.
DEMO_SOURCE_MARKERS: tuple[str, ...] = ("demo", "fixture", "offline")


def is_demo_source(source: str | None) -> bool:
    """True when ``source`` marks the row as demo/offline rather than market data."""
    text = (source or "").lower()
    return any(marker in text for marker in DEMO_SOURCE_MARKERS)


def newest_verified_quotes(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Pick the newest *non-demo* row per symbol from a latest-date-filtered row set.

    ``rows`` is expected to be newest-first per symbol (as returned by the ``quotes_daily``
    join in the desktop adapter). A demo row never wins, even when it is the newest one and
    even when it is the only row for that symbol.
    """
    picked: dict[str, dict[str, Any]] = {}
    for row in rows:
        if is_demo_source(row.get("source")):
            continue
        symbol = row["symbol"]
        current = picked.get(symbol)
        if current is None or str(row.get("fetched_at") or "") > str(current.get("fetched_at") or ""):
            picked[symbol] = dict(row)
    return picked
