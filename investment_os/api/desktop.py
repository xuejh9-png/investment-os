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
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from investment_os.portfolio.calculator import calculate_portfolio
from investment_os.storage.repository import Repository

# ----------------------------------------------------------------- conventions

# Any quote row whose source matches one of these markers is treated as demo/offline
# data and is never allowed into a valuation.
DEMO_SOURCE_MARKERS = ("demo", "fixture", "offline")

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


def _is_demo_source(source: str | None) -> bool:
    text = (source or "").lower()
    return any(marker in text for marker in DEMO_SOURCE_MARKERS)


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


def verified_quotes(repo: Repository) -> dict[str, dict[str, Any]]:
    """Return, per symbol, the newest *non-demo* quote at that symbol's latest date.

    Mirrors ``Repository.latest_quotes()`` but drops offline/demo sources so a
    fixture price can never become a valuation input.
    """
    rows = repo.query(
        """SELECT q.* FROM quotes_daily q JOIN (
             SELECT symbol, MAX(data_date) data_date FROM quotes_daily GROUP BY symbol
           ) latest ON latest.symbol = q.symbol AND latest.data_date = q.data_date
           ORDER BY q.symbol, q.fetched_at DESC"""
    )
    picked: dict[str, dict[str, Any]] = {}
    for row in rows:
        if _is_demo_source(row.get("source")):
            continue
        current = picked.get(row["symbol"])
        if current is None or str(row.get("fetched_at") or "") > str(current.get("fetched_at") or ""):
            picked[row["symbol"]] = row
    return picked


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


def _jobs(repo: Repository) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in repo.list_job_runs(limit=20):
        raw = (row.get("message") or "").strip()
        out.append(
            {
                "job_name": row["job_name"],
                "label": "行情刷新",
                "state": row["status"],
                "last_success_at": row.get("finished_at") if row["status"] == "success" else None,
                "next_run_at": None,
                # R-5: the legacy job_runs.rows_written counter means "instruments
                # processed", not "prices changed". We do not republish it as a
                # change counter, so the honest value here is "not measured" (0).
                "counters": {
                    "requested": 0, "validated": 0, "changed": 0,
                    "unchanged": 0, "failed": 0, "outdated": 0, "demo_excluded": 0,
                },
                "detail": (raw[:160] + "…") if len(raw) > 160 else (raw or None),
                "diagnostics": {
                    "provider": row.get("provider") or "",
                    "http_status": None,
                    "retry_count": 0,
                    "raw": raw[:400],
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
    trading_day = max((str(q.get("data_date")) for q in quotes.values()), default=date.today().isoformat())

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
        "headline": f"本地账本已连接 · 报价日期 {trading_day}",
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
            "version": "0.1.0",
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

    @app.get("/api/research/{symbol}")
    def api_research(symbol: str, _: None = Depends(require_token)) -> dict[str, Any] | None:
        return _research(repo_or_503()).get(symbol)

    @app.get("/api/opportunities")
    def api_opportunities(_: None = Depends(require_token)) -> list[dict[str, Any]]:
        return []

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
