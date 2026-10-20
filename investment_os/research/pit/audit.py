"""G1 audit: can we actually build a survivorship-free, announcement-dated dataset?

The audit pulls a deliberately stratified sample, stores it through :class:`PitStore`,
and then *measures* rather than asserts:

* how many securities exist, how many are delisted, which boards are covered;
* whether delisted names still carry price and fundamentals history;
* whether every fundamental has an announcement date;
* whether the two sources agree on the same number (amount reconciliation);
* whether a snapshot taken at a past date can see a report published later
  (the "time machine" check).

Every number in the returned payload is computed from stored rows, so the report can be
re-derived without trusting this docstring.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Sequence

from investment_os.research.pit.sources import (
    BaoStockSource,
    EastmoneySource,
    SOURCE_BAOSTOCK,
    SOURCE_EASTMONEY,
    SourceUnavailable,
)
from investment_os.research.pit.store import PitStore

#: Stratified on purpose: large-cap vs cyclical vs financial vs growth, and three boards.
#: A sample of convenience (the 30 most famous names) would hide the coverage problem.
SAMPLE_CORE: tuple[str, ...] = (
    # 沪市主板 — 消费/金融/能源/材料
    "sh.600519", "sh.601318", "sh.600036", "sh.600030", "sh.601857",
    "sh.600028", "sh.601088", "sh.600585", "sh.600887", "sh.600690",
    # 深市主板 — 银行/地产/制造/白酒
    "sz.000001", "sz.000002", "sz.000333", "sz.000651", "sz.000858",
    "sz.000895", "sz.000568", "sz.000725",
    # 创业板 — 成长/医药/新能源
    "sz.300750", "sz.300059", "sz.300124", "sz.300760", "sz.300015", "sz.300142",
    # 科创板 — 半导体/软件/硬件
    "sh.688111", "sh.688981", "sh.688036", "sh.688169", "sh.688012", "sh.688008",
)

#: Dates a strategy would actually be evaluated at, including one before the 2018 Q3
#: reporting season — the classic place where a leaky dataset shows a profit it could
#: not have known about.
AS_OF_DATES: tuple[str, ...] = ("2018-10-01", "2020-07-01", "2024-01-02")


@dataclass
class AuditResult:
    payload: dict[str, Any] = field(default_factory=dict)
    gaps: list[str] = field(default_factory=list)


def _pct(part: int, total: int) -> float | None:
    return round(100.0 * part / total, 2) if total else None


def _resolve_sample(
    securities: list[dict], delisted_count: int
) -> tuple[list[dict], list[dict], list[str]]:
    by_symbol = {row["symbol"]: row for row in securities}
    sample = [by_symbol[s] for s in SAMPLE_CORE if s in by_symbol]
    missing = [s for s in SAMPLE_CORE if s not in by_symbol]
    # A-share delistings always spend their final sessions under a name ending in 退.
    # Requiring that marker filters BaoStock's two false positives (securities marked
    # status=0 on 2026-10-19 that are still trading), and spreading the picks over
    # different years stops the sample from being "six companies that died last month".
    delisted = [
        row for row in securities
        if row["is_delisted"] and "退" in row["name"]
        and (row.get("out_date") or "") >= "2016-01-01"
    ]
    by_year: dict[str, dict] = {}
    for row in sorted(delisted, key=lambda r: r.get("out_date") or ""):
        by_year.setdefault((row.get("out_date") or "")[:4], row)
    chosen = [by_year[year] for year in sorted(by_year)[-delisted_count:]]
    return sample + chosen, chosen, missing


def _bar_stats(bars: list[dict]) -> dict[str, Any]:
    if not bars:
        return {"days": 0}
    halts = [b for b in bars if b.get("tradestatus") == 0]
    st_days = [b for b in bars if b.get("is_st") == 1]
    return {
        "days": len(bars),
        "first": bars[0]["date"],
        "last": bars[-1]["date"],
        "halt_days": len(halts),
        "halt_with_price": sum(1 for b in halts if b.get("close") is not None),
        "st_days": len(st_days),
        "missing_close": sum(1 for b in bars if b.get("close") is None),
        "missing_amount": sum(1 for b in bars if b.get("amount") is None),
    }


def _fact_stats(symbol: str, store: PitStore) -> dict[str, Any]:
    with store.connect() as con:
        rows = con.execute(
            """SELECT period_end, field, value, announced_at, available_from, date_confidence
                 FROM pit_facts
                WHERE symbol=? AND superseded_by IS NULL""",
            (symbol,),
        ).fetchall()
    if not rows:
        return {"facts": 0, "periods": 0, "fields": [], "undated": 0, "null_values": 0}
    periods = sorted({r["period_end"] for r in rows})
    undated = sum(1 for r in rows if not r["announced_at"])
    return {
        "facts": len(rows),
        "periods": len(periods),
        "period_first": periods[0],
        "period_last": periods[-1],
        "fields": sorted({r["field"] for r in rows}),
        "undated": undated,
        "undated_pct": _pct(undated, len(rows)),
        "null_values": sum(1 for r in rows if r["value"] is None),
        "conservative_dates": sum(
            1 for r in rows if r["date_confidence"] == "conservative"
        ),
    }


def _time_machine(store: PitStore, symbols: Sequence[str]) -> dict[str, Any]:
    """For each as-of date: what is the newest report visible, and can anything leak?"""
    report: dict[str, Any] = {}
    for as_of in AS_OF_DATES:
        leaks: list[dict] = []
        visible: dict[str, str] = {}
        for symbol in symbols:
            facts = store.facts_as_of(symbol, as_of)
            if not facts:
                continue
            newest = max(f["period_end"] for f in facts.values())
            visible[symbol] = newest
            for name, fact in facts.items():
                if fact["available_from"] > as_of or fact["period_end"] >= as_of:
                    leaks.append(
                        {
                            "symbol": symbol,
                            "field": name,
                            "period_end": fact["period_end"],
                            "available_from": fact["available_from"],
                        }
                    )
        periods = sorted(set(visible.values()))
        report[as_of] = {
            "symbols_with_visible_facts": len(visible),
            "newest_period_end_seen": periods[-1] if periods else None,
            "distinct_periods": periods,
            "leaks": leaks[:20],
            "leak_count": len(leaks),
        }
    return report


def _reconcile(
    store: PitStore, symbols: Sequence[str], limit: int = 12
) -> dict[str, Any]:
    """Two sources, two different questions.

    **EPS** is the number a PE is actually built from, and it must match: BaoStock's
    ``epsTTM`` against EastMoney's ``BASIC_EPS`` on annual periods.

    **Net profit** deliberately does *not* have to match. BaoStock's ``netProfit`` is
    total net profit (including minority interests); EastMoney's ``PARENT_NETPROFIT`` is
    the share attributable to the parent. The first run of this audit compared them and
    reported a 15.6% match rate — which is not a data error, it is a concept mismatch.
    The mismatch rate is kept as evidence so nobody re-introduces the same bug by using
    ``netProfit`` to compute a PE.
    """
    source = EastmoneySource()
    eps_pairs: list[dict] = []
    implied_pairs: list[dict] = []
    profit_pairs: list[dict] = []
    date_mismatches: list[dict] = []
    errors: list[dict] = []
    for symbol in symbols[:limit]:
        code = symbol.split(".")[1]
        try:
            rows = source.profit_facts(code)
        except SourceUnavailable as exc:
            errors.append({"symbol": symbol, "error": str(exc)})
            continue
        vendor = {}
        for row in rows:
            period = (row.get("REPORTDATE") or "")[:10]
            if period:
                vendor[period] = row
        with store.connect() as con:
            stored = con.execute(
                """SELECT period_end, field, value, announced_at FROM pit_facts
                    WHERE symbol=? AND field IN ('eps_ttm','net_profit','total_share')
                      AND superseded_by IS NULL
                    ORDER BY period_end DESC""",
                (symbol,),
            ).fetchall()
        share_by_period = {
            r["period_end"]: r["value"] for r in stored if r["field"] == "total_share"
        }
        seen: set[tuple[str, str]] = set()
        for row in stored:
            period = row["period_end"]
            key = (period, row["field"])
            if key in seen:
                continue
            seen.add(key)
            vendor_row = vendor.get(period)
            if vendor_row is None:
                continue
            announced = (vendor_row.get("NOTICE_DATE") or "")[:10] or None
            if announced and row["announced_at"] and announced != row["announced_at"]:
                date_mismatches.append(
                    {"symbol": symbol, "period_end": period,
                     "baostock": row["announced_at"], "eastmoney": announced}
                )
            if row["field"] == "eps_ttm" and period.endswith("12-31") and row["value"] is not None:
                ours = float(row["value"])
                # (a) vendor EPS: EastMoney uses weighted-average shares, BaoStock uses
                # period-end shares, so a gap here is a *definition* gap.
                theirs = vendor_row.get("BASIC_EPS")
                if theirs:
                    rel = abs(ours - float(theirs)) / max(1e-9, abs(float(theirs)))
                    eps_pairs.append(
                        {"symbol": symbol, "period_end": period,
                         "baostock": ours, "eastmoney": float(theirs), "rel_diff": rel}
                    )
                # (b) same share base: this is the check a PE actually depends on, because
                # market cap = price x period-end shares.
                parent = vendor_row.get("PARENT_NETPROFIT")
                share = share_by_period.get(period)
                if parent and share:
                    implied = float(parent) / float(share)
                    rel = abs(ours - implied) / max(1e-9, abs(implied))
                    implied_pairs.append(
                        {"symbol": symbol, "period_end": period, "baostock": ours,
                         "implied": implied, "rel_diff": rel}
                    )
            if row["field"] == "net_profit" and row["value"] is not None:
                theirs = vendor_row.get("PARENT_NETPROFIT")
                if theirs:
                    rel = abs(float(row["value"]) - float(theirs)) / max(1.0, abs(float(theirs)))
                    profit_pairs.append({"symbol": symbol, "period_end": period,
                                         "rel_diff": rel, "sign_flip": (float(row["value"]) > 0) != (float(theirs) > 0)})

    eps_within = [p for p in eps_pairs if p["rel_diff"] <= 0.01]
    implied_within = [p for p in implied_pairs if p["rel_diff"] <= 0.02]
    profit_same = [p for p in profit_pairs if p["rel_diff"] <= 0.001]
    return {
        "eps_pairs": len(eps_pairs),
        "eps_within_1pct": len(eps_within),
        "eps_within_pct": _pct(len(eps_within), len(eps_pairs)),
        "eps_max_rel_diff": round(max((p["rel_diff"] for p in eps_pairs), default=0.0), 6),
        "eps_worst": sorted(eps_pairs, key=lambda p: p["rel_diff"], reverse=True)[:5],
        "implied_pairs": len(implied_pairs),
        "implied_within_2pct": len(implied_within),
        "implied_within_pct": _pct(len(implied_within), len(implied_pairs)),
        "implied_max_rel_diff": round(max((p["rel_diff"] for p in implied_pairs), default=0.0), 6),
        "implied_worst": sorted(implied_pairs, key=lambda p: p["rel_diff"], reverse=True)[:5],
        "profit_pairs": len(profit_pairs),
        "profit_identical": len(profit_same),
        "profit_identical_pct": _pct(len(profit_same), len(profit_pairs)),
        "profit_sign_flips": sum(1 for p in profit_pairs if p["sign_flip"]),
        "profit_worst": sorted(profit_pairs, key=lambda p: p["rel_diff"], reverse=True)[:5],
        "announce_date_mismatches": date_mismatches[:10],
        "announce_date_mismatch_count": len(date_mismatches),
        "errors": errors[:5],
    }


def _field_coverage(store: PitStore, symbols: Sequence[str]) -> dict[str, Any]:
    """Per-field completeness — a field that is 30% empty cannot drive a screen."""
    if not symbols:
        return {}
    placeholders = ",".join("?" * len(symbols))
    with store.connect() as con:
        rows = con.execute(
            f"""SELECT field, COUNT(*) AS n,
                       SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END) AS nulls,
                       SUM(CASE WHEN announced_at IS NULL THEN 1 ELSE 0 END) AS undated,
                       COUNT(DISTINCT symbol) AS symbols
                  FROM pit_facts
                 WHERE superseded_by IS NULL AND symbol IN ({placeholders})
                 GROUP BY field ORDER BY field""",
            list(symbols),
        ).fetchall()
    return {
        r["field"]: {
            "rows": r["n"],
            "symbols": r["symbols"],
            "nulls": r["nulls"],
            "null_pct": _pct(r["nulls"] or 0, r["n"]),
            "undated": r["undated"],
        }
        for r in rows
    }


def early_check(
    *,
    start_year: int,
    end_year: int,
    symbols: int = 6,
    store: PitStore | None = None,
) -> dict[str, Any]:
    """Spot-check the pre-2016 range without re-running the whole audit.

    The main audit uses a bounded window so it finishes in minutes. The issue asks for
    2012–2025 coverage, so this pass proves the older filings are reachable *and* carry
    announcement dates — on a handful of names, so it costs seconds, not an hour.
    """
    store = store or PitStore()
    started = time.time()
    observed_at = datetime.now().isoformat(timespec="seconds")
    batch = f"g1-early-{datetime.now().strftime('%Y%m%dT%H%M%S')}"
    picked = list(SAMPLE_CORE[:symbols])
    rows: list[dict] = []
    with BaoStockSource() as source:
        calendar = store.trading_calendar()
        for symbol in picked:
            try:
                facts = source.facts(symbol, start_year, end_year)
                counts = store.upsert_facts(
                    symbol, [f.as_dict() for f in facts], calendar=calendar,
                    source=SOURCE_BAOSTOCK, observed_at=observed_at, batch=batch,
                )
                periods = sorted({f.period_end for f in facts})
                rows.append(
                    {
                        "symbol": symbol,
                        "facts": len(facts),
                        "periods": len(periods),
                        "period_first": periods[0] if periods else None,
                        "period_last": periods[-1] if periods else None,
                        "undated": sum(1 for f in facts if not f.announced_at),
                        "inserted": counts["inserted"],
                        "revised": counts["revised"],
                    }
                )
            except Exception as exc:  # noqa: BLE001
                rows.append({"symbol": symbol, "error": str(exc)})
    total = sum(r.get("facts", 0) for r in rows)
    undated = sum(r.get("undated", 0) for r in rows)
    return {
        "batch": batch,
        "generated_at": observed_at,
        "range": f"{start_year}–{end_year}",
        "symbols": rows,
        "facts_total": total,
        "undated": undated,
        "undated_pct": _pct(undated, total),
        "elapsed_s": round(time.time() - started, 1),
    }


def run_audit(
    *,
    start_year: int = 2016,
    end_year: int = 2025,
    bar_start: str = "2012-01-01",
    delisted_count: int = 6,
    store: PitStore | None = None,
    output: Path | None = None,
    progress: bool = True,
    fetch: bool = True,
    carry_timing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pull the sample and return a fully computed coverage report.

    ``fetch=False`` recomputes every metric from rows already in the store. That is how a
    definition fix (for example, comparing EPS on a common share base) can be re-derived
    in seconds instead of re-downloading for fifteen minutes.
    """
    store = store or PitStore()
    started = time.time()
    batch = f"g1-{datetime.now().strftime('%Y%m%dT%H%M%S')}"
    observed_at = datetime.now().isoformat(timespec="seconds")

    failures: list[dict] = []
    timings: list[dict] = []

    with BaoStockSource() as source:
        industry_rows = source.industry_snapshot()
        if fetch:
            securities = source.securities()
            store.upsert_securities(securities, SOURCE_BAOSTOCK, observed_at)
            calendar_raw = source.index_bars("sh.000300", "2005-01-01", "2026-12-31")
            store.upsert_bars(
                "sh.000300",
                [{"date": r["date"], "close": r["close"]} for r in calendar_raw],
                SOURCE_BAOSTOCK,
                observed_at,
            )
        else:
            securities = store.load_securities()
        calendar = store.trading_calendar()

        sample, delisted_sample, missing_core = _resolve_sample(securities, delisted_count)
        if progress:
            print(f"[audit] securities={len(securities)} sample={len(sample)} "
                  f"delisted={len(delisted_sample)} calendar={len(calendar)} fetch={fetch}",
                  flush=True)

        for row in (sample if fetch else []):
            symbol = row["symbol"]
            until = row.get("out_date") or "2026-12-31"
            t0 = time.time()
            try:
                bars = source.bars(symbol, bar_start, until)
                store.upsert_bars(symbol, bars, SOURCE_BAOSTOCK, observed_at)
                t_bars = time.time() - t0
                t0 = time.time()
                facts = source.facts(symbol, start_year, end_year)
                counts = store.upsert_facts(
                    symbol,
                    [f.as_dict() for f in facts],
                    calendar=calendar,
                    source=SOURCE_BAOSTOCK,
                    observed_at=observed_at,
                    batch=batch,
                )
                timings.append(
                    {"symbol": symbol, "bars_s": round(t_bars, 2),
                     "facts_s": round(time.time() - t0, 2), "facts": len(facts)}
                )
                if progress:
                    print(f"[audit] {symbol} bars={len(bars)} facts={len(facts)} "
                          f"{counts}", flush=True)
            except Exception as exc:  # noqa: BLE001 - one bad symbol must not stop the audit
                failures.append({"symbol": symbol, "stage": "ingest", "error": str(exc)})

    # ---- coverage by board -------------------------------------------------
    board_counts: dict[str, int] = {}
    delisted_by_board: dict[str, int] = {}
    for row in securities:
        board_counts[row["board"]] = board_counts.get(row["board"], 0) + 1
        if row["is_delisted"]:
            delisted_by_board[row["board"]] = delisted_by_board.get(row["board"], 0) + 1

    parsed_symbols = [r["symbol"] for r in sample]
    bar_report = {}
    fact_report = {}
    for symbol in parsed_symbols:
        with store.connect() as con:
            rows = con.execute(
                "SELECT date,close,volume,amount,tradestatus,is_st FROM pit_bars "
                "WHERE symbol=? ORDER BY date",
                (symbol,),
            ).fetchall()
        bar_report[symbol] = _bar_stats([dict(r) for r in rows])
        fact_report[symbol] = _fact_stats(symbol, store)

    delisted_report = []
    for row in delisted_sample:
        symbol = row["symbol"]
        stats = bar_report.get(symbol, {})
        facts = fact_report.get(symbol, {})
        delisted_report.append(
            {
                "symbol": symbol,
                "name": row["name"],
                "out_date": row.get("out_date"),
                "bars": stats.get("days", 0),
                "last_bar": stats.get("last"),
                "has_bars_after_delisting": bool(
                    stats.get("last") and row.get("out_date")
                    and stats["last"] > row["out_date"]
                ),
                "facts": facts.get("facts", 0),
                "period_first": facts.get("period_first"),
                "period_last": facts.get("period_last"),
                "undated": facts.get("undated", 0),
            }
        )

    time_machine = _time_machine(store, parsed_symbols)
    reconciliation = _reconcile(store, parsed_symbols[:24])
    universe = _universe_snapshot(store, parsed_symbols, UNIVERSE_DATES)
    pe_loop = _pe_closed_loop(store, parsed_symbols[:12])

    industry_by_symbol = {
        row.get("code"): (row.get("industry") or "").strip() for row in industry_rows
    }
    delisted_without_industry = sum(
        1 for row in securities
        if row["is_delisted"] and not industry_by_symbol.get(row["symbol"])
    )
    try:
        valuation_depth = EastmoneySource().valuation_depth()
    except SourceUnavailable as exc:
        valuation_depth = {"error": str(exc)}

    source_limits = {
        "industry_snapshot": {
            "rows": len(industry_rows),
            "as_of_date": max((row.get("updateDate") or "" for row in industry_rows), default=None),
            "labels_present": sum(1 for value in industry_by_symbol.values() if value),
            "delisted_without_label": delisted_without_industry,
            "delisted_total": sum(1 for row in securities if row["is_delisted"]),
        },
        "valuation_series": valuation_depth,
        "not_covered": ["北交所", "B股"],
    }

    totals_bars = sum(v.get("days", 0) for v in bar_report.values())
    totals_facts = sum(v.get("facts", 0) for v in fact_report.values())
    undated_total = sum(v.get("undated", 0) for v in fact_report.values())
    null_total = sum(v.get("null_values", 0) for v in fact_report.values())

    bars_seconds = [t["bars_s"] for t in timings]
    facts_seconds = [t["facts_s"] for t in timings]
    per_stock_bars = sum(bars_seconds) / len(bars_seconds) if bars_seconds else None
    per_stock_facts = sum(facts_seconds) / len(facts_seconds) if facts_seconds else None
    listed_total = sum(1 for r in securities if not r["is_delisted"])

    timing = {
        "per_stock_bars_s": round(per_stock_bars, 2) if per_stock_bars else None,
        "per_stock_facts_s": round(per_stock_facts, 2) if per_stock_facts else None,
        "estimated_full_market_bars_h": (
            round(per_stock_bars * (listed_total + 300) / 3600, 1)
            if per_stock_bars else None
        ),
        "estimated_full_market_facts_h": (
            round(per_stock_facts * (listed_total + 300) / 3600, 1)
            if per_stock_facts else None
        ),
    }
    if carry_timing and not timing["per_stock_bars_s"]:
        timing = carry_timing

    today = datetime.now().date().isoformat()
    recent = (datetime.now().date() - timedelta(days=30)).isoformat()
    suspect_delisted = sum(
        1 for row in securities
        if row["is_delisted"] and (row.get("out_date") or "") >= recent
    )

    payload: dict[str, Any] = {
        "batch": batch,
        "generated_at": observed_at,
        "elapsed_s": round(time.time() - started, 1),
        "config": {
            "start_year": start_year,
            "end_year": end_year,
            "bar_start": bar_start,
            "delisted_count": delisted_count,
            "sample_size": len(parsed_symbols),
            "as_of_dates": list(AS_OF_DATES),
        },
        "securities": {
            "total": len(securities),
            "listed": listed_total,
            "delisted": len(securities) - listed_total,
            "by_board": board_counts,
            "delisted_by_board": delisted_by_board,
            "earliest_ipo": min((r["ipo_date"] for r in securities if r.get("ipo_date")), default=None),
            "latest_delisting": max((r.get("out_date") or "" for r in securities), default=None),
            "suspect_delisted": suspect_delisted,
            "as_of_today": today,
            "missing_core_symbols": missing_core,
        },
        "coverage": {
            "sample_symbols": len(parsed_symbols),
            "bars_total": totals_bars,
            "bars_with_halt_days": sum(1 for v in bar_report.values() if v.get("halt_days")),
            "bars_with_st_days": sum(1 for v in bar_report.values() if v.get("st_days")),
            "facts_total": totals_facts,
            "facts_undated": undated_total,
            "facts_undated_pct": _pct(undated_total, totals_facts),
            "facts_null_values": null_total,
            "facts_null_pct": _pct(null_total, totals_facts),
        },
        "bars": bar_report,
        "facts": fact_report,
        "field_coverage": _field_coverage(store, parsed_symbols),
        "delisted": delisted_report,
        "time_machine": time_machine,
        "universe": universe,
        "pe_closed_loop": pe_loop,
        "reconciliation": reconciliation,
        "source_limits": source_limits,
        "timing": timing,
        "failures": failures,
    }

    # Report consistency: every KPI must be able to prove its own denominator. A sample
    # count that disagrees with the table it summarises is how a dashboard lies.
    if payload["config"]["sample_size"] != len(payload["bars"]):
        gaps.append(
            f"样本口径不一致：config 记录 {payload['config']['sample_size']} 只，"
            f"行情表实际 {len(payload['bars'])} 只。"
        )
    gaps = _derive_gaps(payload)
    payload["gaps"] = gaps

    store.record_batch(batch, observed_at, json.dumps(payload, ensure_ascii=False))
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def _derive_gaps(payload: dict[str, Any]) -> list[str]:
    """What this dataset provably cannot answer, phrased as findings not excuses."""
    gaps: list[str] = []
    tm = payload["time_machine"]
    leaks = sum(v["leak_count"] for v in tm.values())
    if leaks:
        gaps.append(f"时光机校验发现 {leaks} 条未来数据泄漏，必须先修再谈回测。")
    rec = payload["reconciliation"]
    if rec.get("implied_pairs") and (rec.get("implied_within_pct") or 0) < 95:
        gaps.append(
            f"同股本口径的每股收益一致率 {rec['implied_within_pct']}%"
            f"（{rec['implied_within_2pct']}/{rec['implied_pairs']}），低于 95% 门槛："
            "两源对同一份财报的归母利润存在未解释差异，核对原文前不能进估值。"
        )
    if (rec.get("profit_identical_pct") or 100) < 50:
        gaps.append(
            "两源净利润一致率仅 "
            f"{rec.get('profit_identical_pct')}%：这是合并口径与归母口径的差别，不是数据错误。"
            "任何用 netProfit 直接算 PE 的实现都是错的，必须用 epsTTM 或自算归母利润。"
        )
    undated = payload["coverage"]["facts_undated"]
    if undated:
        gaps.append(f"{undated} 条财务事实没有公告日期，只能用法定披露截止日保守近似。")
    industry = payload["source_limits"]["industry_snapshot"]
    if industry.get("delisted_without_label"):
        gaps.append(
            "行业分类只有当期快照（更新日 "
            f"{industry.get('as_of_date')}），且 {industry['delisted_without_label']} 只退市股"
            "没有行业标签：按‘当时所属行业中位数’比较估值的规则无法严格复现。"
        )
    depth = payload["source_limits"]["valuation_series"]
    if depth.get("first_year_with_rows") and depth["first_year_with_rows"] > 2012:
        gaps.append(
            f"东财逐日 PE/PB 序列最早只到 {depth['first_year_with_rows']} 年，"
            "2012–2017 的估值分位必须自算（收盘价 ÷ 当时已知的 TTM 利润），不能直接用现成 PE 列。"
        )
    return gaps


#: Trading days, not holidays: 2018-10-01 is a knowledge snapshot, but a universe test
#: needs a day when the market actually traded.
UNIVERSE_DATES: tuple[str, ...] = ("2018-09-28", "2020-07-01", "2024-01-02")


def _universe_snapshot(
    store: PitStore,
    symbols: Sequence[str],
    dates: Sequence[str],
    *,
    min_amount: float = 10_000_000.0,
    min_age_years: float = 3.0,
) -> dict[str, Any]:
    """Rebuild "what could I have bought on that day" for the sample.

    Storing delisted companies is not the same as knowing the investable set on a given
    date. This walks every sample symbol against the four things that actually exclude a
    stock: not listed yet, already delisted, suspended/ST on the day, too young or too
    illiquid. The counts are sample-internal on purpose — the full market needs the
    backfill that G1 has not run yet, and pretending otherwise would be the exact
    survivorship problem this is meant to catch.
    """
    from datetime import date as _date
    from collections import Counter, defaultdict

    secs = {row["symbol"]: row for row in store.load_securities()}
    result: dict[str, Any] = {}
    for day in dates:
        counts: Counter[str] = Counter()
        examples: dict[str, list[str]] = defaultdict(list)
        for symbol in symbols:
            sec = secs.get(symbol) or {}
            ipo = sec.get("ipo_date") or ""
            out_date = sec.get("out_date") or ""
            if ipo and ipo > day:
                reason = "未上市"
            elif out_date and out_date <= day:
                reason = "已退市"
            else:
                with store.connect() as con:
                    rows = con.execute(
                        """SELECT date,close,amount,tradestatus,is_st FROM pit_bars
                            WHERE symbol=? AND date<=? ORDER BY date DESC LIMIT 21""",
                        (symbol, day),
                    ).fetchall()
                today = next((r for r in rows if r["date"] == day), None)
                if not rows:
                    reason = "无行情"
                elif today is None:
                    reason = "当日无成交"
                elif today["tradestatus"] == 0:
                    reason = "停牌"
                elif today["is_st"] == 1:
                    reason = "ST"
                else:
                    amounts = sorted(r["amount"] for r in rows if r["amount"])
                    median = amounts[len(amounts) // 2] if amounts else None
                    age = (
                        (_date.fromisoformat(day) - _date.fromisoformat(ipo)).days / 365.25
                        if ipo else None
                    )
                    if age is not None and age < min_age_years:
                        reason = "上市不足3年"
                    elif median is None or median < min_amount:
                        reason = "流动性不足"
                    else:
                        reason = "纳入"
            counts[reason] += 1
            if reason != "纳入" and len(examples[reason]) < 3:
                examples[reason].append(symbol)
        result[day] = {
            "counts": dict(counts),
            "included": counts.get("纳入", 0),
            "total": len(symbols),
            "examples": {k: v for k, v in examples.items()},
        }
    return result


def _pe_closed_loop(
    store: PitStore,
    symbols: Sequence[str],
    *,
    limit: int = 12,
    tolerance: float = 0.10,
) -> dict[str, Any]:
    """Price x shares / PIT earnings, checked against a third party's PE series.

    This closes three separate lines at once: the unadjusted price, the share base and
    the earnings that were knowable on that date. If any of them is wrong, the computed
    PE drifts away from EastMoney's published PE_TTM.
    """
    source = EastmoneySource()
    pairs: list[dict] = []
    errors: list[dict] = []
    for symbol in symbols[:limit]:
        code = symbol.split(".")[1]
        try:
            series = source.valuation_series(code, "2018-01-01", "2026-12-31")
        except SourceUnavailable as exc:
            errors.append({"symbol": symbol, "error": str(exc)})
            continue
        if not series:
            continue
        step = max(1, len(series) // 6)
        for row in series[::step][:6]:
            day = (row.get("TRADE_DATE") or "")[:10]
            vendor_pe = row.get("PE_TTM")
            if not day or not vendor_pe or float(vendor_pe) <= 0:
                continue
            facts = store.facts_as_of(symbol, day)
            eps = facts.get("eps_ttm", {}).get("value")
            if not eps or eps <= 0:
                continue
            with store.connect() as con:
                bar = con.execute(
                    "SELECT close FROM pit_bars WHERE symbol=? AND date=?", (symbol, day)
                ).fetchone()
            if bar is None or bar["close"] is None:
                continue
            ours = float(bar["close"]) / float(eps)
            rel = abs(ours - float(vendor_pe)) / float(vendor_pe)
            pairs.append(
                {
                    "symbol": symbol,
                    "date": day,
                    "period_end": facts["eps_ttm"]["period_end"],
                    "pe_ours": round(ours, 3),
                    "pe_vendor": round(float(vendor_pe), 3),
                    "rel_diff": rel,
                }
            )
    within = [p for p in pairs if p["rel_diff"] <= tolerance]
    return {
        "pairs": len(pairs),
        "within_pct": _pct(len(within), len(pairs)),
        "tolerance": tolerance,
        "median_rel_diff": (
            round(sorted(p["rel_diff"] for p in pairs)[len(pairs) // 2], 4) if pairs else None
        ),
        "worst": sorted(pairs, key=lambda p: p["rel_diff"], reverse=True)[:5],
        "errors": errors[:5],
    }
