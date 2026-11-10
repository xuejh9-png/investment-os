"""Real-data → desktop-contract adapter, and the loopback-only FastAPI app.

The front end (``frontend/src/types.ts``) consumes one ``AppData`` object. This module
builds that object from the *real* SQLite ledger. Nothing here invents numbers:

  * ``null`` is returned wherever the ledger genuinely cannot answer;
  * quote rows whose source is a demo/offline fixture are **excluded** from every
    valuation (this is the R-1 data-trust hole closed at the read boundary, without
    touching the historical schema or the accounting rules);
  * every price/value carries provenance so the UI can label it.
"""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from investment_os import __version__
from investment_os.data.intraday import QuoteService
from investment_os.portfolio.calculator import calculate_portfolio
from investment_os.storage.quote_quality import (
    DEMO_SOURCE_MARKERS,
    newest_verified_quotes,
)
from investment_os.storage.repository import Repository

# Process-wide quote cache: one instance so 60-second polling shares the 55-second TTL.
# It never touches SQLite; intraday prices are display-only.
_QUOTE_SERVICE = QuoteService()

# A-share dates are Shanghai dates. The bridge may run on a Mac set to another timezone;
# "today" for quote freshness must not follow the laptop's locale.
_CN_TZ = ZoneInfo("Asia/Shanghai")


def _cn_today() -> date:
    return datetime.now(_CN_TZ).date()

# ----------------------------------------------------------------- conventions

# Origins a real desktop webview may use. Anything else is rejected outright.
ALLOWED_ORIGINS = {
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "null",
}


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _asset_type_of(symbol: str, market: str | None) -> str:
    if (market or "").upper() == "ETF":
        return "etf"
    if symbol[:3] in {"159", "150", "510", "511", "512", "513", "515", "516", "518", "560", "561", "562", "563", "588"}:
        return "etf"
    if symbol[:2] in {"15", "16", "50", "51", "52", "56", "58"}:
        return "etf"
    return "stock"


def _market_of(market: str | None) -> str:
    text = (market or "CN").upper()
    if text in {"HK", "US"}:
        return text
    return "CN"


def _not_demo_sql(alias: str) -> tuple[str, tuple[str, ...]]:
    """SQL fragment excluding demo/offline sources, built from the one marker list.

    The marker list lives in ``quote_quality``; this function only translates it into
    SQL so the identical rule is applied *before* ``MAX(data_date)`` (L-20). Copying the
    literals here would recreate the drift the single guard exists to prevent.
    """
    clause = " AND ".join(
        f"lower(coalesce({alias}.source, '')) NOT LIKE ?" for _ in DEMO_SOURCE_MARKERS
    )
    params = tuple(f"%{marker}%" for marker in DEMO_SOURCE_MARKERS)
    return clause, params


def verified_quotes(repo: Repository) -> dict[str, dict[str, Any]]:
    """Return, per symbol, the newest *non-demo* quote at that symbol's latest date.

    Demo/offline rows are filtered **before** the per-symbol ``MAX(data_date)`` (L-20).
    Taking the latest date first and filtering afterwards deleted a symbol whenever its
    newest day held only a fixture row: the older real close existed but never reached
    the valuation. The outer filter is defence in depth for a real and a demo row that
    share the newest date.

    The filtering rule itself lives in ``investment_os.storage.quote_quality`` so it can
    be unit-tested without FastAPI.
    """
    inner_filter, params = _not_demo_sql("q")
    outer_filter, outer_params = _not_demo_sql("qd")
    rows = repo.query(
        f"""SELECT qd.* FROM quotes_daily qd JOIN (
             SELECT q.symbol, MAX(q.data_date) AS data_date
             FROM quotes_daily q
             WHERE {inner_filter}
             GROUP BY q.symbol
           ) latest ON latest.symbol = qd.symbol AND latest.data_date = qd.data_date
           WHERE {outer_filter}
           ORDER BY qd.symbol, qd.fetched_at DESC""",
        params + outer_params,
    )
    return newest_verified_quotes(rows)


def _prov(kind: str, label: str, *, source_ref: str | None = None, as_of: str | None = None,
          checked_at: str, is_demo: bool = False) -> dict[str, Any]:
    return {
        "kind": kind,
        "label": label,
        "source_ref": source_ref,
        "as_of": as_of,
        "checked_at": checked_at,
        "is_demo": is_demo,
    }


# ------------------------------------------------------------------- sections


def _accounts(repo: Repository, checked_at: str) -> list[dict[str, Any]]:
    accounts = repo.list_accounts()
    out: list[dict[str, Any]] = []
    for row in accounts:
        cash_verified = bool(row.get("cash_verified"))
        out.append(
            {
                "id": f"acc-{row['id']}",
                "name": row["name"],
                "account_type": row["account_type"],
                "currency": row["currency"],
                # A screenshot baseline is not a live broker balance. Until a real
                # connector exists, we report the snapshot as such, not as "current".
                "verified_total": None,
                "verified_cash": float(row["opening_cash"]) if cash_verified and row.get("opening_cash") is not None else None,
                "tier": "screenshot_snapshot",
                "completeness": "partial",
                "sync_capability": "snapshot_only",
                "provenance": _prov(
                    "user_snapshot_screenshot",
                    "用户提供的券商截图基线；准确交易时间待确认",
                    source_ref=row.get("notes"),
                    as_of=row.get("opening_as_of"),
                    checked_at=checked_at,
                ),
            }
        )
    return out


def _holdings(repo: Repository, portfolio: dict[str, Any], checked_at: str) -> list[dict[str, Any]]:
    snap_derived: dict[str, bool] = {}
    for snap in repo.latest_snapshots():
        # average_cost NULL means the stored cost was derived from
        # (market value − floating P&L); surface that honestly.
        snap_derived[str(snap["symbol"])] = snap.get("average_cost") is None

    out: list[dict[str, Any]] = []
    for pos in portfolio["positions"]:
        symbol = pos["symbol"]
        verified = pos["basis"] == "latest_quote"
        quote_as_of = pos.get("valuation_date")
        if verified:
            quote_label = f"公开日线（{pos.get('price_source')}）"
            quote_kind = "public_market_data"
        elif pos["basis"] == "historical_snapshot":
            quote_label = "仅历史截图市值，无合格当日报价"
            quote_kind = "user_snapshot_screenshot"
        else:
            quote_label = "无可用报价"
            quote_kind = "computed_rule"
        out.append(
            {
                "id": f"{pos['account_id']}-{symbol}",
                "symbol": symbol,
                "name": pos["name"],
                "market": _market_of(pos.get("market")),
                "asset_type": _asset_type_of(symbol, pos.get("market")),
                "account_id": f"acc-{pos['account_id']}",
                "quantity": pos["quantity"],
                "average_cost": pos["average_cost"],
                "cost_is_derived": bool(snap_derived.get(symbol, False)),
                "mark_price": pos["mark_price"] if verified else None,
                "mark_price_date": pos["valuation_date"] if verified else None,
                "market_value": pos["market_value"],
                "unrealized_pnl": pos["unrealized_pnl"],
                "realized_pnl": pos["realized_pnl"],
                "research_state": "undiscovered",
                "quote_provenance": _prov(
                    quote_kind, quote_label, source_ref=pos.get("price_source"),
                    as_of=quote_as_of, checked_at=checked_at,
                ),
                "cost_provenance": _prov(
                    "user_snapshot_screenshot",
                    "截图市值 − 截图浮动盈亏 推导（非券商流水）" if snap_derived.get(symbol) else "券商截图平均成本",
                    as_of="2026-10-09T00:00:00+08:00",
                    checked_at=checked_at,
                ),
                "stale": bool(pos["stale"]),
                "needs_reconciliation": False,
            }
        )
    return out


_STATE_BY_STATUS = {"watching": "screening", "tracking": "tracking", "paused": "paused"}


def _watchlist(repo: Repository) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in repo.list_watchlist():
        out.append(
            {
                "symbol": row["symbol"],
                "name": row["name"],
                "market": _market_of(row.get("market")),
                "asset_type": row.get("asset_type") or "stock",
                # Honest: this is the local watchlist table, not a broker export.
                "source": "local_watchlist",
                "research_state": _STATE_BY_STATUS.get(row.get("status"), "screening"),
                "last_sync": None,
                "thesis_id": None,
                "theme": row.get("theme"),
            }
        )
    return out


_SEVERITY_TO_LEVEL = {"critical": 1, "high": 2, "medium": 3, "low": 3}


def _notifications(repo: Repository) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in repo.list_alerts():
        out.append(
            {
                "id": f"alert-{row['id']}",
                "level": _SEVERITY_TO_LEVEL.get(str(row.get("severity")), 3),
                "title": row["title"],
                "detail": row["detail"],
                "symbol": row.get("symbol"),
                "created_at": row["triggered_at"],
                "review_state": "read" if row.get("status") == "read" else "unread",
                "source_url": row.get("source_ref"),
            }
        )
    return out


def _events(repo: Repository, checked_at: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in repo.list_disclosures():
        out.append(
            {
                "id": f"disc-{row['id']}",
                "symbol": row["symbol"],
                "event_type": "公告",
                "title": row["title"],
                "fact": (row.get("content") or "").strip() or row["title"],
                "severity": "medium" if row.get("importance") in (None, "normal") else row["importance"],
                "published_at": row.get("published_at"),
                "collected_at": row.get("fetched_at") or checked_at,
                "review_state": "read" if row.get("acknowledged") else "unread",
                "thesis_symbol": None,
                "thesis_impact": None,
                "open_questions": [],
                "evidence": (
                    [{"url": row.get("source_url"), "title": row["title"],
                      "source_name": row.get("source") or "未注明来源",
                      "published_at": row.get("published_at")}]
                    if row.get("source_url") else []
                ),
                "revision_of": None,
                "inference": None,
                "is_demo": False,
            }
        )
    return out


def _research(repo: Repository) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for row in repo.list_research():
        symbol = row["symbol"]
        dossier = out.setdefault(
            symbol,
            {
                "symbol": symbol,
                "name": symbol,
                "market": "CN",
                "asset_type": _asset_type_of(symbol, None),
                "research_state": "deep_research",
                "one_line_thesis": None,
                "one_line_thesis_author": None,
                "last_analysis_at": None,
                "verified_facts": [],
                "open_questions": [q for q in (row.get("questions") or "").splitlines() if q.strip()],
                "counterarguments": [],
                "valuation": {
                    "method": row.get("valuation_method"),
                    "bear": None, "base": None, "bull": None,
                    "computable": False,
                    "blocked_reason": "估值三情景尚未结构化",
                },
                "etf_template": None,
                "versions": [],
                "events": [],
            },
        )
        dossier["versions"].append(
            {
                "version": row["version"],
                "author": "user",
                "created_at": row.get("created_at") or "",
                "note": (row.get("thesis") or "")[:200],
                "review_status": "approved",
                "rule_or_model_version": "manual",
            }
        )
    return out


_JOB_LABELS = {"refresh_quotes": "行情刷新", "refresh_daily_closes": "收盘日线更新"}

# Provider failures are translated into plain language for the investment pages. Host
# names, URLs and stack traces belong in the technical-diagnostics view only
# (design-brief-desktop/04: "英文技术字段不能直接裸露在投资使用页").
_FAILURE_MARKERS: tuple[tuple[str, str], ...] = (
    ("ProxyError", "本地网络代理不可用"),
    ("Max retries exceeded", "多次重试后仍连不上数据源"),
    ("Timeout", "数据源响应超时"),
    ("HTTPSConnectionPool", "数据源连接失败"),
)

_FALLBACK_MARKER = "离线演示回退"


def _plain_failure_reason(raw: str) -> str:
    for marker, text in _FAILURE_MARKERS:
        if marker in raw:
            return text
    return "数据源返回异常"


def _failed_symbol_count(raw: str) -> int:
    head = raw.split(_FALLBACK_MARKER)[0]
    return sum(1 for part in head.split("; ") if re.match(r"^[A-Za-z0-9._-]+: ", part.strip()))


def _fallback_symbol_count(raw: str) -> int:
    if _FALLBACK_MARKER not in raw:
        return 0
    tail = raw.split(_FALLBACK_MARKER, 1)[1]
    return len([part for part in tail.replace(":", "").split(",") if part.strip()])


def _jobs(repo: Repository) -> list[dict[str, Any]]:
    """One entry per job kind, showing its most recent run, worded for a non-engineer.

    The raw provider message is preserved only in ``diagnostics.raw``; the investment
    pages must never show a hostname, a URL query string or a stack trace.
    """
    runs = repo.list_job_runs(limit=200)  # newest first
    order: list[str] = []
    latest: dict[str, dict[str, Any]] = {}
    last_success: dict[str, str] = {}
    for row in runs:
        name = row["job_name"]
        if name not in latest:
            latest[name] = row
            order.append(name)
        if name not in last_success and row["status"] == "success" and row.get("finished_at"):
            last_success[name] = row["finished_at"]

    out: list[dict[str, Any]] = []
    for name in order:
        row = latest[name]
        raw = (row.get("message") or "").strip()
        status = row["status"]
        failed = _failed_symbol_count(raw)
        fell_back = _fallback_symbol_count(raw)

        if status == "success":
            # A historical success must not read as "prices are current today".
            data_date = str(row.get("data_date") or "")[:10]
            if not data_date:
                detail = "本轮已完成，但账本没有记录报价日期。"
            elif data_date < _cn_today().isoformat():
                try:
                    age_days = (_cn_today() - date.fromisoformat(data_date)).days
                    age_text = f"{age_days} 天前" if age_days > 0 else "此前"
                except ValueError:
                    age_text = "此前"
                detail = f"最近一次成功在 {data_date}（{age_text}），当前报价已过期；请重新刷新行情。"
            else:
                detail = "全部标的已取到最新行情。"
        elif status == "failed":
            detail = f"本轮没有取到任何行情（{_plain_failure_reason(raw)}）。仍保留上一次的可靠报价。"
        elif failed:
            detail = f"{failed} 个标的这次没取到行情（{_plain_failure_reason(raw)}）。仍保留上一次的可靠报价。"
        else:
            detail = f"本轮部分完成（{_plain_failure_reason(raw)}）。仍保留上一次的可靠报价。"
        if fell_back:
            detail += f" 另有 {fell_back} 个标的曾被演示数据兜底，已排除，不计入任何估值。"

        out.append(
            {
                "job_name": name,
                "label": _JOB_LABELS.get(name, name),
                "state": status,
                "last_success_at": last_success.get(name),
                "next_run_at": None,
                # R-5: the legacy job_runs.rows_written counter means "instruments
                # processed", not "prices changed". We do not republish it as a
                # change counter, so the honest value here is "not measured" (0).
                "counters": {
                    "requested": 0, "validated": 0, "changed": 0,
                    "unchanged": 0, "failed": 0, "outdated": 0, "demo_excluded": 0,
                },
                "detail": detail,
                "diagnostics": {
                    "provider": row.get("provider") or "",
                    "http_status": None,
                    "retry_count": 0,
                    "raw": raw[:600],
                },
            }
        )
    return out


# ------------------------------------------------------------------- assembly


def build_app_data(repo: Repository, *, scenario: str, stale_after_days: int = 4) -> dict[str, Any]:
    checked_at = _now_iso()
    quotes = verified_quotes(repo)
    portfolio = calculate_portfolio(repo, stale_after_days=stale_after_days, quotes_override=quotes)

    accounts = _accounts(repo, checked_at)
    holdings = _holdings(repo, portfolio, checked_at)
    watchlist = _watchlist(repo)
    events = _events(repo, checked_at)
    notifications = _notifications(repo)
    jobs = _jobs(repo)

    expected_symbols = {h["symbol"] for h in holdings} | {w["symbol"] for w in watchlist}
    covered_symbols = {s for s in expected_symbols if s in quotes}
    verified_security_value = sum(
        h["market_value"] for h in holdings if h["market_value"] is not None and not h["stale"]
    )
    largest = max(
        (h["market_value"] for h in holdings if h["market_value"] is not None and not h["stale"]),
        default=None,
    )
    trading_day = max((str(q.get("data_date")) for q in quotes.values()), default=_cn_today().isoformat())

    # "connected" means a live data channel. A screenshot baseline is NOT a connection,
    # so it must not inflate coverage — the UI would otherwise imply a live broker link.
    connected = sum(1 for a in accounts if a["sync_capability"] in {"readonly_api", "export_file"})
    coverage_ratio = (len(covered_symbols) / len(expected_symbols)) if expected_symbols else None

    health = {
        "checked_at": checked_at,
        "trading_day": trading_day,
        "quote_coverage": {"covered": len(covered_symbols), "expected": len(expected_symbols)},
        "disclosure_coverage": {"covered": 0, "expected": len(expected_symbols)},
        "account_coverage": {"connected": connected, "known": len(accounts)},
        "jobs": jobs,
        "is_demo": False,
    }

    today_brief = {
        # 标题不写「报价日期」：这里的 trading_day 是账本里日线数据的日期，
        # 账本没更新时会比今天旧很多，写在标题上会被读成「今天的报价」。
        # 数据日只在明确标注的地方出现（health.trading_day / 状态栏「交易日」）。
        "headline": "本地账本已连接",
        "check_scope": "本机 SQLite 账本 + 公开日线报价（演示/离线数据已排除）",
        "priority_items": [e for e in events if e["review_state"] == "unread"][:5],
        "portfolio_summary": {
            "verified_market_value": verified_security_value if holdings else None,
            "account_coverage_ratio": (connected / len(accounts)) if accounts else None,
            "quote_coverage_ratio": coverage_ratio,
            "concentration_weight": (largest / verified_security_value) if (largest and verified_security_value) else None,
            "concentration_note": "按已通过质量筛选的持仓市值计算；不含现金与未覆盖账户。",
            "caveat": "账户仅覆盖用户提供的截图快照，并非全部资产；未接入券商只读接口，不做整体收益率。",
        },
    }

    return {
        "scenario": scenario,
        "health": health,
        "today_brief": today_brief,
        "accounts": accounts,
        "holdings": holdings,
        "watchlist": watchlist,
        "events": events,
        "research": _research(repo),
        "opportunities": [],
        "decisions": [],
        "notifications": notifications,
        "review_due": [],
    }


# ------------------------------------------------------------------- fastapi


def create_app(db_path: str | Path, token: str, *, stale_after_days: int = 4) -> FastAPI:
    db_path = Path(db_path)
    app = FastAPI(title="Investment OS Desktop Bridge", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(ALLOWED_ORIGINS),
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["x-investment-os-token"],
    )

    state: dict[str, Any] = {
        "db_path": db_path,
        "started_at": _now_iso(),
        "pid": os.getpid(),
        "db_ok": False,
        "db_error": None,
        "repo": None,
    }
    if not db_path.exists():
        state["db_error"] = f"数据库不存在：{db_path}"
    else:
        try:
            state["repo"] = Repository(db_path)
            with sqlite3.connect(db_path) as probe:
                state["db_ok"] = probe.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            if not state["db_ok"]:
                state["db_error"] = "SQLite 完整性检查未通过"
        except Exception as exc:  # pragma: no cover - defensive
            state["db_error"] = f"{type(exc).__name__}: {exc}"

    def require_token(
        x_investment_os_token: str | None = Header(default=None),
        origin: str | None = Header(default=None),
    ) -> None:
        if origin is not None and origin not in ALLOWED_ORIGINS:
            raise HTTPException(status_code=403, detail="origin not allowed")
        if not x_investment_os_token or x_investment_os_token != token:
            raise HTTPException(status_code=401, detail="invalid or missing session token")

    def repo_or_503() -> Repository:
        if not state["db_ok"] or state["repo"] is None:
            raise HTTPException(status_code=503, detail=state["db_error"] or "数据库不可读")
        return state["repo"]

    @app.get("/health")
    def health(_: None = Depends(require_token)) -> dict[str, Any]:
        return {
            "status": "ok" if state["db_ok"] else "degraded",
            "version": __version__,
            "pid": state["pid"],
            "started_at": state["started_at"],
            "db_readable": state["db_ok"],
            "db_path": str(state["db_path"]),
            "db_error": state["db_error"],
        }

    @app.get("/api/snapshot")
    def snapshot(
        scenario: str = Query(default="healthy"),
        _: None = Depends(require_token),
    ) -> dict[str, Any]:
        return build_app_data(repo_or_503(), scenario=scenario, stale_after_days=stale_after_days)

    @app.get("/api/health")
    def api_health(_: None = Depends(require_token)) -> dict[str, Any]:
        return build_app_data(repo_or_503(), scenario="healthy", stale_after_days=stale_after_days)["health"]

    @app.get("/api/quotes")
    def api_quotes(
        symbols: str = Query(default=""),
        force: bool = Query(default=False),
        _: None = Depends(require_token),
    ) -> dict[str, Any]:
        """Intraday reference prices for A-shares, on-exchange ETFs and indexes.

        Deliberately separate from ``quotes_daily``: this endpoint never writes the
        ledger and its numbers are labelled display-only by the UI.  Failures come back
        as plain-Chinese ``errors`` rather than a fabricated zero.
        """

        wanted = [part.strip() for part in symbols.split(",") if part.strip()]
        if not wanted:
            raise HTTPException(status_code=400, detail="缺少 symbols 参数")
        return _QUOTE_SERVICE.snapshot(wanted, force=force)

    @app.get("/api/accounts")
    def api_accounts(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        return _accounts(repo_or_503(), _now_iso())

    @app.get("/api/holdings")
    def api_holdings(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        repo = repo_or_503()
        portfolio = calculate_portfolio(repo, stale_after_days=stale_after_days, quotes_override=verified_quotes(repo))
        return _holdings(repo, portfolio, _now_iso())

    @app.get("/api/watchlist")
    def api_watchlist(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        return _watchlist(repo_or_503())

    @app.get("/api/events")
    def api_events(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        return _events(repo_or_503(), _now_iso())

    @app.get("/api/opportunities")
    def api_opportunities(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        # Kept for the legacy 机会 page contract. The real candidates live under
        # /api/research/board; this thin projection lets older clients show the top names
        # instead of a hard-coded empty list, while marking them as research candidates.
        from investment_os.research import snapshot as research_snapshot

        board = research_snapshot.load_snapshot() or {}
        rows = (board.get("candidates") or {}).get("candidates") or []
        return [
            {
                "symbol": row["symbol"],
                "name": row["name"],
                "score": row.get("score"),
                "price": row.get("price"),
                "data_as_of": row.get("data_as_of"),
                "source": "research_snapshot",
                "is_demo": False,
            }
            for row in rows
        ]

    # ------------------------------------------------------------ research lab
    @app.get("/api/research/board")
    def api_research_board(_: None = Depends(require_token)) -> dict[str, Any]:
        """One aggregated payload for 市场状态 / 量化研究 / 机会雷达.

        Reads a pre-computed snapshot; never runs a backtest inside the request. When the
        snapshot is missing the response says so (``status: NOT_READY``) with the build
        state — it does not return zeroes that look like real research.
        """
        from investment_os.research import snapshot as research_snapshot

        data = research_snapshot.load_snapshot()
        if data is None:
            return {
                "status": "NOT_READY",
                "build": research_snapshot.build_state(),
                "message": "研究数据尚未生成。可运行 `python -m investment_os.cli research-build`。",
            }
        data["build"] = research_snapshot.build_state()
        return data

    @app.get("/api/research/opportunities")
    def api_value_opportunities(
        refresh: bool = Query(default=False), _: None = Depends(require_token)
    ) -> dict[str, Any]:
        # A finite in-memory scan requested by the opportunity page. No ledger,
        # schema mutation or new bridge write path; auth runs before the worker.
        from investment_os.research.scanner import SERVICE

        return SERVICE.get(refresh=refresh)

    @app.get("/api/research/radar/status")
    def api_radar_status(_: None = Depends(require_token)) -> dict[str, Any]:
        """Read-only: when the radar ran, when it will run, and what is on disk.

        Deliberately separate from the board itself so the page can explain a slow or
        failed scan without re-running one, and so "auto" can be told apart from "manual".
        """
        from investment_os.research import radar_scheduler, radar_store

        return {
            "schedule": radar_scheduler.describe(),
            "last_auto": radar_store.last_run(kinds=radar_store.SCHEDULED_TRIGGERS),
            "last_manual": radar_store.last_run(kinds=("manual",)),
            "runs": radar_store.read_runs(limit=30),
            "snapshot": radar_store.snapshot_summary(radar_store.load_latest()),
        }

    @app.get("/api/research/company/{symbol}")
    def api_research_company(
        symbol: str, _: None = Depends(require_token)
    ) -> dict[str, Any]:
        """单公司财务事实面板：只读、白名单字段、缺失即 UNKNOWN。

        与 ``/api/research/{symbol}`` 的研究卡不同，这里的事实来自本地 PIT 研究库
        （``$APP_DATA_DIR/research/pit.db``），不读也不写正式账本。价格是盘中参考价，
        明确标注「不进入正式估值」。
        """
        code = symbol.strip()
        if not (len(code) == 6 and code.isdigit()):
            raise HTTPException(status_code=400, detail="股票代码必须是六位数字")

        from investment_os.research.pit.panel import build_company_panel

        name_hint = None
        repo = state.get("repo")
        if repo is not None:
            try:
                name_hint = next(
                    (row["name"] for row in _watchlist(repo) if str(row["symbol"]) == code),
                    None,
                )
            except Exception:  # a ledger problem must not hide the research facts
                name_hint = None

        panel = build_company_panel(code, name_hint=name_hint)
        if panel["coverage"] != "COVERED":
            # Most new screen selections are outside the small local PIT sample.
            # There is no usable EPS to prefill; an unrelated quote request must
            # not delay the explicit uncovered/unavailable facts response.
            panel["price"] = {
                "value": None,
                "reason": "本地财务未覆盖；初筛参考价保留在人工确认记录，当前价可在行情页查看",
                "notice": "盘中参考价，不进入正式估值。",
            }
            return panel
        try:
            snapshot = _QUOTE_SERVICE.snapshot([code])
        except Exception as exc:  # noqa: BLE001 - report, never fabricate a price
            panel["price"] = {
                "value": None,
                "reason": f"报价服务不可用：{type(exc).__name__}",
                "notice": "盘中参考价，不进入正式估值。",
            }
            return panel
        quote = (snapshot.get("quotes") or [None])[0]
        if quote is None:
            error = (snapshot.get("errors") or [{}])[0].get("reason")
            panel["price"] = {
                "value": None,
                "reason": error or "行情源未返回该标的",
                "notice": "盘中参考价，不进入正式估值。",
            }
            return panel
        panel["price"] = {
            "value": quote.get("price"),
            "source": quote.get("source"),
            "quote_time": quote.get("quote_time"),
            "fetched_at": snapshot.get("fetched_at"),
            "is_stale": quote.get("is_stale"),
            "stale_reason": quote.get("stale_reason"),
            "market_state_label": snapshot.get("market_state_label"),
            "notice": "盘中参考价，不进入正式估值；手工输入价格时以你的来源为准。",
        }
        return panel

    @app.get("/api/research/experiments/{exp_id}")
    def api_research_experiment(exp_id: str, _: None = Depends(require_token)) -> dict[str, Any]:
        from investment_os.research import lab
        from investment_os.research.store import ResearchStore

        report = lab.load_report(ResearchStore(), exp_id)
        if report is None:
            raise HTTPException(status_code=404, detail="实验不存在或已被清理")
        return report

    # Declared AFTER the literal /api/research/* routes on purpose: this catch-all would
    # otherwise swallow /api/research/board and return null for a symbol named "board".
    @app.get("/api/research/{symbol}")
    def api_research(symbol: str, _: None = Depends(require_token)) -> dict[str, Any] | None:
        return _research(repo_or_503()).get(symbol)

    @app.get("/api/decisions")
    def api_decisions(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        return []

    @app.get("/api/notifications")
    def api_notifications(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        return _notifications(repo_or_503())

    @app.exception_handler(HTTPException)
    def http_error(_request: Any, exc: HTTPException) -> JSONResponse:  # pragma: no cover
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})

    return app
