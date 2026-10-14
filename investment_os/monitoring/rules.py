from __future__ import annotations

import hashlib
from datetime import date
from typing import Any

from investment_os.portfolio.performance import max_drawdown
from investment_os.storage.repository import Repository, utc_now


def _fingerprint(*parts: object) -> str:
    return hashlib.sha256("|".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def scan_risks(
    repo: Repository,
    portfolio: dict[str, Any],
    *,
    concentration_threshold: float = 0.40,
    daily_move_threshold: float = 0.07,
) -> dict[str, int]:
    created = 0
    positions = portfolio["positions"]
    total = float(portfolio["confirmed_total_assets"] or 0)
    for position in positions:
        value = position["market_value"]
        if value is not None and total > 0:
            weight = value / total
            if weight >= concentration_threshold:
                period = date.today().strftime("%Y-%m-%d")
                created += repo.add_alert(
                    fingerprint=_fingerprint("concentration", position["account"], position["symbol"], period),
                    alert_type="concentration",
                    severity="high" if weight >= 0.60 else "medium",
                    symbol=position["symbol"],
                    title=f"{position['symbol']} 持仓集中度需复核",
                    detail=f"占已确认总资产 {weight:.1%}，阈值 {concentration_threshold:.0%}。这不是卖出信号。",
                    basis={"weight": weight, "threshold": concentration_threshold, "scope": "confirmed_assets"},
                    triggered_at=utc_now(),
                )
        if position["stale"]:
            created += repo.add_alert(
                fingerprint=_fingerprint("stale", position["symbol"], position["valuation_date"]),
                alert_type="stale_quote",
                severity="medium",
                symbol=position["symbol"],
                title=f"{position['symbol']} 报价过期或仅有历史快照",
                detail=f"估值日期 {position['valuation_date'] or '未知'}；禁止视为实时行情。",
                basis={"valuation_date": position["valuation_date"], "source": position["price_source"]},
                triggered_at=utc_now(),
            )

    for quote in repo.latest_quotes():
        previous = quote["previous_close"]
        if previous and float(previous) > 0:
            change = float(quote["close"]) / float(previous) - 1
            if abs(change) >= daily_move_threshold:
                created += repo.add_alert(
                    fingerprint=_fingerprint("daily_move", quote["symbol"], quote["data_date"], daily_move_threshold),
                    alert_type="daily_move",
                    severity="high" if abs(change) >= 0.10 else "medium",
                    symbol=quote["symbol"],
                    title=f"{quote['symbol']} 单日价格变动需复核",
                    detail=f"变动 {change:+.2%}，触发阈值 ±{daily_move_threshold:.0%}。",
                    basis={"change": change, "threshold": daily_move_threshold, "data_date": quote["data_date"]},
                    triggered_at=utc_now(),
                )
    scopes = repo.query("SELECT DISTINCT account_scope FROM nav_history ORDER BY account_scope")
    scope = None
    if scopes:
        names = [row["account_scope"] for row in scopes]
        scope = "confirmed_portfolio" if "confirmed_portfolio" in names else names[0]
    nav_rows = repo.query(
        "SELECT * FROM nav_history WHERE account_scope=? ORDER BY data_date", (scope,)
    ) if scope else []
    drawdown = max_drawdown(row["nav"] for row in nav_rows)
    if drawdown is not None:
        level = next((value for value in (0.25, 0.20, 0.15) if -drawdown >= value), None)
        if level:
            created += repo.add_alert(
                fingerprint=_fingerprint("drawdown", level, nav_rows[-1]["data_date"]),
                alert_type="drawdown",
                severity={0.15: "medium", 0.20: "high", 0.25: "critical"}[level],
                title=f"组合回撤达到 {abs(drawdown):.1%}",
                detail=f"从完整净值曲线计算，越过 {level:.0%} 复核线；30%是承受上限而非止损保证。",
                basis={"drawdown": drawdown, "threshold": level, "account_scope": scope},
                triggered_at=utc_now(),
            )
    return {"created": created, "total": len(repo.list_alerts())}


def disclosure_triggers_ai(disclosure: dict[str, Any]) -> bool:
    if disclosure.get("importance") == "major":
        return True
    text = f"{disclosure.get('title', '')} {disclosure.get('content', '')}"
    keywords = ("重大", "业绩预告", "利润", "退市", "处罚", "停牌", "收购", "重组", "临床", "获批")
    return any(word in text for word in keywords)
