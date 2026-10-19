"""Experiment orchestration: dataset -> backtest -> persisted, reproducible report.

An experiment id is a hash of (dataset id, strategy, lookback, rebalance, top-k). Running
the same command twice produces the same id and an identical report — that is the whole
point of calling it reproducible. A run that cannot be reproduced is marked
``INSUFFICIENT_DATA`` and carries the reason instead of an empty chart.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from investment_os.research import backtest, dataset as dataset_mod, regime, strategies
from investment_os.research.paths import experiments_dir
from investment_os.research.store import ResearchStore

CN_TZ = ZoneInfo("Asia/Shanghai")


def _now() -> str:
    return datetime.now(CN_TZ).isoformat(timespec="seconds")


def experiment_id(dataset_id: str, strategy: str, lookback: int, rebalance: int, top_k: int) -> str:
    payload = f"{dataset_id}|{strategy}|{lookback}|{rebalance}|{top_k}"
    return hashlib.sha1(payload.encode()).hexdigest()[:12]


def market_state(store: ResearchStore, *, as_of: str | None = None, with_history: bool = True) -> dict:
    """Assemble everything the 市场状态 page needs. Never raises for missing data."""
    index_symbols = list(dataset_mod.BENCHMARKS)
    index_bars = store.load_bars(index_symbols)
    sector_symbols = list(dataset_mod.SECTOR_ETFS)
    sector_bars = store.load_bars(sector_symbols)

    universe = store.load_universe()
    pool_symbols = [row["symbol"] for row in universe]
    pool_bars = store.load_bars(pool_symbols) if pool_symbols else {}

    state = regime.compute_market_state(
        index_bars=index_bars,
        pool_bars=pool_bars,
        sector_bars=sector_bars,
        sector_names=dataset_mod.SECTOR_ETFS,
        as_of=as_of,
    )
    if not state.get("available"):
        return state

    if with_history:
        state["history"] = regime.state_history(index_bars, step=5)
        state["history_note"] = "历史曲线仅用指数趋势与波动重建，不含当日市场宽度"
    state["universe"] = {
        "as_of": (store.get_meta("universe") or {}).get("as_of"),
        "size": len(universe),
        "coverage_note": (store.get_meta("universe") or {}).get("coverage_note"),
    }
    state["source"] = "腾讯财经（公开网页接口，准实时/延迟数据）"
    state["computed_at"] = _now()
    return state


def _calendar(index_bars: list[dict], start: str | None, end: str | None) -> list[str]:
    dates = [b["date"] for b in index_bars]
    return [d for d in dates if (not start or d >= start) and (not end or d <= end)]


def run_experiment(
    *,
    store: ResearchStore,
    dataset: dict,
    strategy: str,
    lookback: int | None = None,
    rebalance_days: int = 20,
    top_k: int = 20,
    persist: bool = True,
) -> dict:
    spec = strategies.STRATEGIES.get(strategy)
    if spec is None:
        raise ValueError(f"unknown strategy: {strategy}")
    lookback = lookback or spec["default_lookback"]

    payload = dataset.get("payload") or {}
    usable: list[str] = payload.get("usable") or []
    if len(usable) < top_k:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": f"质量合格标的只有 {len(usable)} 只，少于持仓数 {top_k}",
            "strategy": strategy,
        }

    panel = store.load_bars(usable, start=dataset.get("start_date"), end=dataset.get("end_date"))
    panel = {s: bars for s, bars in panel.items() if len(bars) >= 80}
    index_bars = store.load_bars(["sh000300"]).get("sh000300", [])
    calendar = _calendar(index_bars, dataset.get("start_date"), dataset.get("end_date"))
    if len(calendar) < 90:
        return {"status": "INSUFFICIENT_DATA", "reason": "交易日历不足 90 天", "strategy": strategy}

    exp_id = experiment_id(dataset["id"], strategy, lookback, rebalance_days, top_k)
    signal = spec["factory"](lookback, top_k)
    result = backtest.run_backtest(
        panel,
        calendar=calendar,
        signal_fn=signal,
        rebalance_days=rebalance_days,
        top_k=top_k,
        benchmark=index_bars,
        label=f"{spec['label']} · {lookback}日观察 · {rebalance_days}日调仓",
        warmup=max(60, lookback + 5),
    )

    history = regime.state_history(store.load_bars(["sh000300"]), step=5)
    if result.get("status") == "OK":
        result["regime_performance"] = backtest.split_by_regime(result["equity_curve"], history)
        result["benchmark_name"] = "沪深300"
    else:
        result["regime_performance"] = {}

    report = {
        "id": exp_id,
        "created_at": _now(),
        "status": result.get("status", "UNKNOWN"),
        "strategy": strategy,
        "strategy_label": spec["label"],
        "strategy_description": spec["description"],
        "params": {
            "lookback": lookback,
            "rebalance_days": rebalance_days,
            "top_k": top_k,
        },
        "dataset": {
            "id": dataset["id"],
            "start": dataset.get("start_date"),
            "end": dataset.get("end_date"),
            "symbols": len(usable),
            "rows": dataset.get("rows"),
            "source": dataset.get("source"),
            "note": dataset.get("note"),
        },
        "period": {
            "start": result.get("metrics", {}).get("start"),
            "end": result.get("metrics", {}).get("end"),
            "trading_days": result.get("metrics", {}).get("trading_days"),
        },
        "metrics": result.get("metrics", {}),
        "regime_performance": result.get("regime_performance", {}),
        "equity_curve": result.get("equity_curve", []),
        "trades": result.get("trades", [])[:400],
        "trade_count_total": len(result.get("trades", [])),
        "assumptions": result.get("assumptions", []),
        "reason": result.get("reason"),
        "reproduce": (
            f"python -m investment_os.cli research-run --strategy {strategy} "
            f"--lookback {lookback} --rebalance {rebalance_days} --top {top_k}"
        ),
    }

    if persist:
        path = experiments_dir() / f"{exp_id}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        store.save_experiment(
            {
                "id": exp_id,
                "created_at": report["created_at"],
                "strategy": strategy,
                "params": report["params"],
                "dataset_id": dataset["id"],
                "status": report["status"],
                "metrics": report["metrics"],
                "report_path": str(path),
            }
        )
    return report


def run_battery(
    *,
    store: ResearchStore,
    dataset: dict,
    top_k: int = 20,
    persist: bool = True,
) -> list[dict]:
    """The minimum comparison set: three hypotheses across observation/holding periods."""
    plan = [
        ("momentum", 20, 5),
        ("momentum", 20, 20),
        ("momentum", 40, 20),
        ("low_vol", 20, 20),
        ("low_vol", 20, 40),
        ("mean_reversion", 5, 5),
        ("mean_reversion", 5, 10),
    ]
    reports = []
    for strategy, lookback, rebalance in plan:
        reports.append(
            run_experiment(
                store=store,
                dataset=dataset,
                strategy=strategy,
                lookback=lookback,
                rebalance_days=rebalance,
                top_k=top_k,
                persist=persist,
            )
        )
    return reports


def comparison_table(reports: list[dict]) -> list[dict]:
    rows = []
    for r in reports:
        m = r.get("metrics") or {}
        rows.append(
            {
                "id": r.get("id"),
                "strategy": r.get("strategy"),
                "label": r.get("strategy_label"),
                "lookback": (r.get("params") or {}).get("lookback"),
                "rebalance": (r.get("params") or {}).get("rebalance_days"),
                "status": r.get("status"),
                "total_return": m.get("total_return"),
                "benchmark_return": m.get("benchmark_total_return"),
                "excess_return": m.get("excess_total_return"),
                "max_drawdown": m.get("max_drawdown"),
                "sharpe": m.get("sharpe"),
                "turnover": m.get("turnover_annual"),
                "trade_count": m.get("trade_count"),
            }
        )
    return rows


def load_report(store: ResearchStore, exp_id: str) -> dict | None:
    path = experiments_dir() / f"{exp_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
