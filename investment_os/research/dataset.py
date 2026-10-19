"""Dataset construction: code universe, liquidity ranking, price ingestion, quality gate.

The honesty rules that shape this module:

  * The universe is *built from observed quotes*, not a hard-coded list of favourites.
    Every run enumerates the exchange code ranges, keeps only codes the feed actually
    answers, then ranks by traded amount. The ranking date and rule are stored with the
    snapshot so a later reader can tell which day's liquidity it reflects.
  * Coverage is reported, never implied: ``symbols_requested`` vs ``symbols_loaded`` and
    the list of failures are part of the dataset record. "Top 300 by turnover" is **not**
    the whole market and must never be labelled as such.
  * Bars are 前复权 (forward-adjusted). The feed caps history at 640 trading days; that
    ceiling is written into the dataset note instead of being hidden.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Sequence
from zoneinfo import ZoneInfo

from investment_os.research import feed
from investment_os.research.store import ResearchStore

CN_TZ = ZoneInfo("Asia/Shanghai")
SOURCE = "腾讯财经/前复权日线"

# Every A-share board: Shanghai main (600/601/603/605), STAR (688), Shenzhen main
# (000/001/002/003), ChiNext (300/301). Ranges are enumerated, not assumed to be dense:
# only codes the feed answers enter the universe.
CODE_RANGES: tuple[tuple[str, int, int], ...] = (
    ("sh", 600000, 600999),
    ("sh", 601000, 601999),
    ("sh", 603000, 603999),
    ("sh", 605000, 605999),
    ("sh", 688000, 688999),
    ("sz", 1, 999),
    ("sz", 1000, 1999),
    ("sz", 2000, 2999),
    ("sz", 3000, 3999),
    ("sz", 300000, 300999),
    ("sz", 301000, 301999),
)

# Indices used for benchmark and regime. Not part of the investable universe.
BENCHMARKS = {
    "sh000300": "沪深300",
    "sh000905": "中证500",
    "sz399006": "创业板指",
}

# Industry strength is proxied by liquid sector ETFs: the free feed carries no GICS-style
# classification, and inventing one from name keywords would be fabrication. Each entry is
# an ETF with a stated sector mapping; the UI labels it "行业ETF代理".
SECTOR_ETFS = {
    "sh512480": "半导体",
    "sh512010": "医药",
    "sh512800": "银行",
    "sh512880": "证券",
    "sh515030": "新能源车",
    "sh512660": "军工",
    "sh512400": "有色金属",
    "sh515790": "光伏",
    "sh159928": "消费",
    "sh512690": "白酒",
    "sh512170": "医疗",
    "sh512980": "传媒",
    "sh159869": "游戏",
    "sh515880": "通信",
    "sh512720": "计算机",
    "sh159995": "芯片",
}


def _today() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d")


def _now() -> str:
    return datetime.now(CN_TZ).isoformat(timespec="seconds")


def enumerate_symbols(*, workers: int = 6) -> tuple[list[str], dict]:
    """Probe every board range and return the codes the feed actually knows."""
    candidates: list[str] = []
    for prefix, lo, hi in CODE_RANGES:
        for code in range(lo, hi + 1):
            candidates.append(f"{prefix}{code:06d}")

    batches = [candidates[i : i + 200] for i in range(0, len(candidates), 200)]
    known: list[str] = []
    failures: list[str] = []

    def run(batch: list[str]) -> tuple[list[str], str | None]:
        try:
            quotes = feed.batch_quotes(batch)
            return list(quotes.keys()), None
        except Exception as exc:  # keep going; a failed batch is reported, not hidden
            return [], f"{batch[0]}..{batch[-1]}: {type(exc).__name__}"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run, b): b for b in batches}
        for future in as_completed(futures):
            found, error = future.result()
            known.extend(found)
            if error:
                failures.append(error)

    known.sort()
    meta = {
        "probed": len(candidates),
        "answered": len(known),
        "batches": len(batches),
        "failed_batches": len(failures),
        "failures": failures[:5],
        "probed_at": _now(),
    }
    return known, meta


def build_universe(top_n: int = 300, *, store: ResearchStore | None = None, workers: int = 6) -> dict:
    """Rank all answered codes by traded amount and keep the top ``top_n``."""
    store = store or ResearchStore()
    symbols, meta = enumerate_symbols(workers=workers)
    if not symbols:
        raise RuntimeError("universe build failed: feed returned no symbols")
    quotes = feed.batch_quotes(symbols)
    ranked = []
    for symbol, quote in quotes.items():
        amount = quote.amount_cny
        if amount is None or amount <= 0:
            continue  # suspended or never traded today — excluded, and counted below
        ranked.append(
            {
                "symbol": symbol,
                "name": quote.name,
                "amount_cny": amount,
                "rank": 0,
            }
        )
    ranked.sort(key=lambda r: r["amount_cny"], reverse=True)
    for i, row in enumerate(ranked, start=1):
        row["rank"] = i
    selected = ranked[:top_n]
    as_of = _today()
    store.save_universe(as_of, selected, source="腾讯财经/当日成交额排名")
    summary = {
        "as_of": as_of,
        "requested": top_n,
        "selected": len(selected),
        "answered": meta["answered"],
        "ranked": len(ranked),
        "excluded_no_turnover": len(quotes) - len(ranked),
        "rule": f"沪深A股全部代码段 -> 当日成交额降序取前 {top_n}",
        "coverage_note": (
            f"覆盖为「当日成交额前 {top_n} 名」，不是全市场；"
            f"共应答 {meta['answered']} 个代码，其中 {len(quotes) - len(ranked)} 个当日无成交被排除。"
        ),
        "source": "腾讯财经",
        "fetched_at": _now(),
    }
    store.set_meta("universe", summary)
    return {**summary, "symbols": selected}


def ingest_bars(
    symbols: Sequence[str],
    *,
    store: ResearchStore | None = None,
    workers: int = 4,
    start: str = "2019-01-01",
) -> dict:
    """Download daily bars for ``symbols``; one failure never aborts the batch.

    Tencent is primary (前复权). When it refuses — its gateway rate-limits bursts — the
    Sina series is used and tagged **不复权**, so a mixed dataset is visible rather than
    silently treated as uniformly adjusted.

    Workers download and return bars; the main thread performs every write, so SQLite
    sees one writer and each row keeps the source tag of the URL it actually came from.
    """
    store = store or ResearchStore()
    fetched_at = _now()
    loaded: list[str] = []
    failed: list[dict] = []
    fallback_symbols: list[str] = []
    kept_adjusted: list[str] = []
    rows = 0

    def run(symbol: str) -> tuple[str, list[dict], str, str | None]:
        try:
            bars = feed.daily_bars(symbol, start=start)
            if not bars:
                raise RuntimeError("empty series")
            return symbol, bars, feed.SOURCE_TENCENT, None
        except Exception as primary_error:
            try:
                bars = feed.sina_bars(symbol, count=feed.MAX_BARS)
                if not bars:
                    raise RuntimeError("empty fallback series")
                return symbol, bars, feed.SOURCE_SINA, None
            except Exception as fallback_error:
                return (
                    symbol,
                    [],
                    "",
                    f"{type(primary_error).__name__}: {str(primary_error)[:70]} | "
                    f"fallback {type(fallback_error).__name__}: {str(fallback_error)[:50]}",
                )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for symbol, bars, source, error in pool.map(run, symbols):
            if error:
                failed.append({"symbol": symbol, "error": error})
                continue
            # Never overwrite an already-adjusted series with an unadjusted fallback: that
            # would silently change the return series of a symbol that was fine yesterday.
            # The next successful Tencent pass rewrites the rows and clears the mix.
            if source == feed.SOURCE_SINA and store.symbol_has_source(symbol, "前复权"):
                kept_adjusted.append(symbol)
                continue
            rows += store.upsert_bars(symbol, bars, source, fetched_at)
            loaded.append(symbol)
            if source == feed.SOURCE_SINA:
                fallback_symbols.append(symbol)

    result = {
        "requested": len(symbols),
        "loaded": len(loaded),
        "failed": len(failed),
        "failed_sample": failed[:10],
        "rows_written": rows,
        "fallback_unadjusted": len(fallback_symbols),
        "fallback_sample": fallback_symbols[:10],
        "kept_previous_adjusted": len(kept_adjusted),
        "source": SOURCE,
        "fetched_at": fetched_at,
    }
    store.set_meta("last_ingest", result)
    return result


def ingest_support_series(*, store: ResearchStore | None = None) -> dict:
    """Indices and sector ETFs — needed by regime rules and benchmark comparison."""
    store = store or ResearchStore()
    wanted = list(BENCHMARKS) + list(SECTOR_ETFS)
    return ingest_bars(wanted, store=store, workers=5)


def quality_gate(
    symbol: str,
    bars: list[dict],
    *,
    min_bars: int = 120,
    max_stale_days: int = 10,
    reference_date: str | None = None,
) -> dict:
    """Decide whether a symbol may enter research results, and say why not.

    Returns ``{"usable": bool, "reasons": [...], "warnings": [...], "last_date": ...}``.
    A symbol is excluded for a *stated* reason; it is never silently dropped.
    """
    reasons: list[str] = []
    warnings: list[str] = []
    if not bars:
        return {"usable": False, "reasons": ["无任何日线数据"], "warnings": [], "last_date": None}

    last_date = bars[-1]["date"]
    if len(bars) < min_bars:
        reasons.append(f"历史长度不足：{len(bars)} < {min_bars} 个交易日")

    if reference_date:
        from datetime import date as _date

        try:
            gap = (_date.fromisoformat(reference_date) - _date.fromisoformat(last_date)).days
            if gap > max_stale_days:
                reasons.append(f"最新数据停在 {last_date}（距参考日 {gap} 天）")
        except ValueError:
            pass

    recent = bars[-20:]
    zero_volume = sum(1 for b in recent if b["volume"] <= 0)
    if zero_volume >= 5:
        reasons.append(f"近 20 日有 {zero_volume} 天零成交（疑似停牌）")

    # Data-integrity checks: prices must be positive and high/low must bracket open/close.
    bad = 0
    for bar in bars[-250:]:
        if min(bar["open"], bar["close"], bar["high"], bar["low"]) <= 0:
            bad += 1
        elif bar["high"] < max(bar["open"], bar["close"]) - 1e-6:
            bad += 1
        elif bar["low"] > min(bar["open"], bar["close"]) + 1e-6:
            bad += 1
    if bad:
        reasons.append(f"{bad} 根日线 OHLC 不合法")

    # A single >60% daily move in an adjusted series usually means a split artefact or a
    # bad print. Flag it instead of using it as a "signal".
    jumps = 0
    for prev, cur in zip(bars[-121:-1], bars[-120:]):
        if prev["close"] > 0 and abs(cur["close"] / prev["close"] - 1) > 0.6:
            jumps += 1
    if jumps:
        warnings.append(f"近 120 日出现 {jumps} 次 >60% 单日跳变（疑似复权/异常报价）")

    return {
        "usable": not reasons,
        "reasons": reasons,
        "warnings": warnings,
        "last_date": last_date,
        "bars": len(bars),
    }


def build_dataset(
    *,
    store: ResearchStore | None = None,
    top_n: int = 300,
    workers: int = 8,
    refresh_universe: bool = True,
    refresh_prices: bool = True,
    min_bars: int = 120,
) -> dict:
    """End-to-end: universe -> bars -> quality gate -> dataset manifest."""
    store = store or ResearchStore()
    notes: list[str] = []

    if refresh_universe or not store.load_universe():
        universe = build_universe(top_n=top_n, store=store)
    else:
        universe = store.get_meta("universe") or {}
    symbols = [row["symbol"] for row in store.load_universe()]
    if not symbols:
        raise RuntimeError("dataset build failed: empty universe")

    if refresh_prices:
        ingest_report = ingest_bars(symbols, store=store, workers=workers)
        ingest_support_series(store=store)
    else:
        ingest_report = {}

    bars_by_symbol = store.load_bars(symbols)
    reference_date = max((bars[-1]["date"] for bars in bars_by_symbol.values() if bars), default=None)
    quality = {
        symbol: quality_gate(symbol, bars, min_bars=min_bars, reference_date=reference_date)
        for symbol, bars in bars_by_symbol.items()
    }
    usable = [s for s, q in quality.items() if q["usable"]]
    excluded = {s: q["reasons"] for s, q in quality.items() if not q["usable"]}
    all_dates = sorted({b["date"] for bars in bars_by_symbol.values() for b in bars})
    rows = sum(len(b) for b in bars_by_symbol.values())

    dataset_id = hashlib.sha1(
        json.dumps(
            {
                "symbols": sorted(usable),
                "start": all_dates[0] if all_dates else None,
                "end": all_dates[-1] if all_dates else None,
                "rows": rows,
                "source": SOURCE,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()[:12]

    if ingest_report and ingest_report.get("failed"):
        notes.append(f"{ingest_report['failed']} 只标的日线下载失败（未进入样本）")
    if ingest_report and ingest_report.get("fallback_unadjusted"):
        notes.append(
            f"{ingest_report['fallback_unadjusted']} 只使用新浪不复权日线（腾讯接口限流），"
            "这些标的的收益可能含除权跳空"
        )
    if excluded:
        notes.append(f"{len(excluded)} 只未通过质量门")
    notes.append("历史长度受免费接口上限约束（约 640 个交易日）")
    notes.append("行业相对强弱用行业 ETF 代理，非官方行业分类")
    notes.append(
        "股票池按「构建当日成交额」选出，含幸存者偏差与选择偏差："
        "历史回测用今天的活跃股回看过去，收益不可外推；退市/长期停牌样本缺失"
    )

    dataset = {
        "id": dataset_id,
        "created_at": _now(),
        "start_date": all_dates[0] if all_dates else None,
        "end_date": all_dates[-1] if all_dates else None,
        "symbols": len(usable),
        "rows": rows,
        "source": SOURCE,
        "note": "；".join(notes),
        "payload": {
            "usable": usable,
            "excluded": excluded,
            "ingest": ingest_report,
            "universe": universe,
            "reference_date": reference_date,
        },
    }
    store.save_dataset(dataset)
    return dataset


def load_panel(
    store: ResearchStore, symbols: Sequence[str], *, start: str, end: str
) -> dict[str, list[dict]]:
    return store.load_bars(list(symbols), start=start, end=end)
