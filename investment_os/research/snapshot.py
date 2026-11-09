"""Snapshot builder: compute once, read many.

The desktop bridge must answer in milliseconds and must never run a backtest inside a
request handler. This module produces one JSON file that the API serves as-is, and it
records the exact dataset id, build time and bias notes that produced it.

Rebuild triggers are explicit (CLI / refresh endpoint / daily staleness). A stale
snapshot is *labelled stale* rather than silently presented as today's research.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from investment_os.research import dataset as dataset_mod
from investment_os.research import lab, scanner
from investment_os.research.paths import research_dir
from investment_os.research.store import ResearchStore

CN_TZ = ZoneInfo("Asia/Shanghai")
SNAPSHOT_NAME = "snapshot.json"
_BUILD_LOCK = threading.Lock()
_BUILD_STATE: dict = {"running": False, "started_at": None, "error": None, "step": None}


def _now() -> datetime:
    return datetime.now(CN_TZ)


def snapshot_path():
    return research_dir() / SNAPSHOT_NAME


def build_state() -> dict:
    return dict(_BUILD_STATE)


def load_snapshot(*, max_age_hours: float = 12.0) -> dict | None:
    path = snapshot_path()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    built = data.get("built_at")
    if built:
        try:
            age = _now() - datetime.fromisoformat(built)
            data["stale"] = age > timedelta(hours=max_age_hours)
            data["age_hours"] = round(age.total_seconds() / 3600, 1)
        except ValueError:
            data["stale"] = True
    return data


def build_snapshot(
    *,
    top_n: int = 400,
    top_k: int = 15,
    refresh_prices: bool = True,
    refresh_universe: bool = True,
    store: ResearchStore | None = None,
    include_experiments: bool = False,
) -> dict:
    """Refresh market data; historical experiments require an explicit opt-in."""
    store = store or ResearchStore()

    def step(name: str) -> None:
        _BUILD_STATE["step"] = name

    step("构建股票池与日线")
    dataset = dataset_mod.build_dataset(
        store=store,
        top_n=top_n,
        workers=12,
        refresh_universe=refresh_universe,
        refresh_prices=refresh_prices,
    )

    step("计算市场状态")
    market = lab.market_state(store)

    reports = []
    if include_experiments:
        step("运行策略实验")
        reports = lab.run_battery(store=store, dataset=dataset, top_k=top_k, persist=True)

    step("计算机会候选")
    candidates = scanner.compute_candidates(store=store, dataset=dataset, top_n=8, persist=True)

    experiments = []
    for report in reports:
        experiments.append(
            {
                "id": report.get("id"),
                "strategy": report.get("strategy"),
                "label": report.get("strategy_label"),
                "description": report.get("strategy_description"),
                "params": report.get("params"),
                "status": report.get("status"),
                "metrics": report.get("metrics"),
                "regime_performance": report.get("regime_performance"),
                "equity_curve": report.get("equity_curve") or [],
                "assumptions": report.get("assumptions"),
                "reason": report.get("reason"),
                "dataset": report.get("dataset"),
                "reproduce": report.get("reproduce"),
                "trade_count_total": report.get("trade_count_total"),
            }
        )

    snapshot = {
        "status": "READY" if dataset.get("symbols") else "EMPTY",
        "built_at": _now().isoformat(timespec="seconds"),
        "dataset": {
            "id": dataset.get("id"),
            "start": dataset.get("start_date"),
            "end": dataset.get("end_date"),
            "symbols": dataset.get("symbols"),
            "rows": dataset.get("rows"),
            "source": dataset.get("source"),
            "note": dataset.get("note"),
            "universe": (dataset.get("payload") or {}).get("universe"),
            "excluded": len((dataset.get("payload") or {}).get("excluded") or {}),
        },
        "market": market,
        "experiments": experiments,
        "experiments_enabled": include_experiments,
        "comparison": lab.comparison_table(reports),
        "candidates": candidates,
        "bias_note": (
            "股票池按构建当日成交额选出，含幸存者与选择偏差。"
            + ("回测用今天的活跃股回看过去，绝对收益不可外推。" if include_experiments else
               "仅用于市场状态观察；未运行策略实验。机会初筛使用独立的全量估值源。")
        ),
        "source_note": "腾讯财经公开网页接口（准实时/延迟），非交易所行情；历史为前复权日线。",
    }

    path = snapshot_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    _BUILD_STATE.update({"step": "完成", "error": None, "last_built_at": snapshot["built_at"]})
    return snapshot


def build_in_background(**kwargs) -> bool:
    """Start one background rebuild; returns False when one is already running."""
    if not _BUILD_LOCK.acquire(blocking=False):
        return False

    def run() -> None:
        _BUILD_STATE.update({"running": True, "started_at": _now().isoformat(timespec="seconds"), "error": None, "step": "准备"})
        try:
            build_snapshot(**kwargs)
        except Exception as exc:  # surfaced to the UI, never swallowed
            _BUILD_STATE["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        finally:
            _BUILD_STATE["running"] = False
            _BUILD_LOCK.release()

    threading.Thread(target=run, name="research-build", daemon=True).start()
    return True
