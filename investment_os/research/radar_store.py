"""Append-only radar run log plus the latest candidate snapshot.

Where this lives
----------------
``$APP_DATA_DIR/research/radar/`` — the same boundary as ``research/snapshot.json``.
This module must never import ``Repository`` or open ``investment_os.db``: the opportunity
radar is research, not accounting, and a scan must not be able to touch the ledger.

Why append-only
---------------
The candidate list is a *decision record*, not a cache. Rewriting it in place would let a
later scan silently restate what an earlier scan claimed was cheap (and would erase the
"first seen at this price" evidence the acceptance spec requires). So:

* every run appends one JSON line to ``runs.jsonl`` — success, failure, skip, catch-up;
* ``latest.json`` is replaced atomically, but each row carries its ``first_seen_*`` fields
  forward from the previous snapshot instead of being regenerated.

Nothing here decides *whether* to scan; that belongs to ``radar_scheduler``.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from investment_os.research.paths import research_dir

CN = ZoneInfo("Asia/Shanghai")

RUNS_NAME = "runs.jsonl"
LATEST_NAME = "latest.json"

#: ``auto`` runs at 19:00, ``catchup`` covers a slot the Mac missed, ``manual`` is the
#: button, ``page`` is the first open of an empty profile. Kept apart on purpose: the
#: status endpoint must be able to say *which* of them produced the current list.
TRIGGERS = ("auto", "catchup", "manual", "page")
SCHEDULED_TRIGGERS = ("auto", "catchup")


def radar_dir() -> Path:
    path = research_dir() / "radar"
    path.mkdir(parents=True, exist_ok=True)
    return path


def runs_path() -> Path:
    return radar_dir() / RUNS_NAME


def latest_path() -> Path:
    return radar_dir() / LATEST_NAME


def now_iso() -> str:
    return datetime.now(CN).isoformat(timespec="seconds")


def idempotency_key(data_day: str | None, rule_version: str | None) -> str | None:
    """Data day + rule version. Same key means "the same answer for the same question"."""
    if not data_day or not rule_version:
        return None
    return f"{data_day}|{rule_version}"


# --------------------------------------------------------------------------- runs


def append_run(record: dict[str, Any]) -> dict[str, Any]:
    """Append one run record. A run log is never rewritten, only extended."""
    row = dict(record)
    row.setdefault("recorded_at", now_iso())
    path = runs_path()
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return row


def read_runs(*, limit: int | None = 50) -> list[dict[str, Any]]:
    """Newest first. A corrupt line is skipped rather than failing the whole status page."""
    path = runs_path()
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    rows.reverse()
    return rows[:limit] if limit is not None else rows


def last_run(
    *, kinds: Iterable[str] | None = None, statuses: Iterable[str] | None = None
) -> dict[str, Any] | None:
    wanted_kinds = set(kinds) if kinds else None
    wanted_status = set(statuses) if statuses else None
    for row in read_runs(limit=None):
        if wanted_kinds is not None and row.get("trigger") not in wanted_kinds:
            continue
        if wanted_status is not None and row.get("status") not in wanted_status:
            continue
        return row
    return None


def last_success(*, kinds: Iterable[str] | None = None) -> dict[str, Any] | None:
    return last_run(kinds=kinds, statuses=("SUCCESS",))


# ----------------------------------------------------------------------- snapshot


def load_latest() -> dict[str, Any] | None:
    path = latest_path()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def save_latest(board: dict[str, Any]) -> dict[str, Any]:
    """Atomic replace. The file is written before the run line so a crash never logs a
    success whose snapshot is missing."""
    path = latest_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return board


def snapshot_summary(board: dict[str, Any] | None) -> dict[str, Any] | None:
    if not board:
        return None
    return {
        "as_of": board.get("as_of"),
        "computed_at": board.get("computed_at"),
        "rule_version": board.get("rule_version"),
        "candidates": len(board.get("candidates") or []),
        "saved_at": board.get("saved_at"),
    }


# ------------------------------------------------------------------------ history


def _removed_reason(board: dict[str, Any], symbol: str) -> str:
    coverage = board.get("coverage") or {}
    for row in coverage.get("excluded_sample") or []:
        if str(row.get("symbol")) == symbol:
            return str(row.get("reason") or "UNKNOWN")
    return "本轮未进入优先名单（质量门或数据缺失，见覆盖漏斗）；未逐只记录原因 = UNKNOWN"


def merge_history(board: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    """Carry first-seen evidence forward and diff against the previous list.

    ``first_seen_day``/``first_seen_price`` are the only honest way to answer "was this
    cheap when it was first picked, or only after it went up?" — they must survive reruns.
    """
    prev_rows = {row.get("symbol"): row for row in (previous or {}).get("candidates") or []}
    current: dict[str, dict[str, Any]] = {}
    fresh: list[str] = []
    kept: list[str] = []
    for row in board.get("candidates") or []:
        symbol = row.get("symbol")
        if not symbol:
            continue
        old = prev_rows.get(symbol) or {}
        row["first_seen_day"] = old.get("first_seen_day") or row.get("data_as_of")
        row["first_seen_price"] = (
            old.get("first_seen_price") if old.get("first_seen_price") is not None else row.get("price")
        )
        row["first_seen_rule_version"] = old.get("first_seen_rule_version") or row.get("rule_version")
        row["seen_runs"] = int(old.get("seen_runs") or 0) + 1
        row["appearance"] = "retained" if old else "new"
        current[symbol] = row
        (kept if old else fresh).append(symbol)
    removed = [
        {
            "symbol": symbol,
            "name": old.get("name"),
            "last_seen_day": old.get("data_as_of"),
            "last_rank": old.get("rank"),
            "reason": _removed_reason(board, symbol),
        }
        for symbol, old in prev_rows.items()
        if symbol not in current
    ]
    board["history"] = {
        "previous_as_of": (previous or {}).get("as_of"),
        "previous_computed_at": (previous or {}).get("computed_at"),
        "new": fresh,
        "retained": kept,
        "removed": removed,
        "note": (
            "新增=本轮首次入选；保留=上轮也在名单；移出=上轮在、本轮不在。"
            "移出原因取本轮覆盖漏斗可核对项，取不到即 UNKNOWN。历史只追加，不回填。"
        ),
    }
    board["saved_at"] = now_iso()
    return board
