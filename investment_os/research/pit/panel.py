"""单公司财务事实面板（只读）。

给桌面 App 的「研究」页提供一块可核对的事实区：报告期、公告日、来源、口径、
缺失项。它**不写任何库**，也不预测价值；三情景估值仍然只由用户输入的假设决定。

三条硬规则（与 G1 结论一致）：

1. `net_profit` 是**合并**净利润，含少数股东。归母只能用 ``eps_ttm × 期末总股本``
   推算，且必须标成「推算」并给出误差来源——绝不能把合并值当归母。
2. 缺失就是 ``None`` + ``unknown``，不补 0、不猜、不用行业均值填。
3. 更正/撤回没有版本历史（G1 已确认），所以每个面板都带一条固定的版本风险提示。

安全性：只接受六位数字代码；只读白名单字段；SQL 参数化；不返回任何本机路径。
"""

from __future__ import annotations

import math
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from investment_os.research.paths import pit_db_path

#: 只展示这些字段。加字段要同时改前端与测试，不允许把整张表直出。
FIELD_SPECS: tuple[tuple[str, str, str], ...] = (
    ("parent_net_profit", "归母净利润（TTM，推算）", "money"),
    ("net_profit", "合并净利润（含少数股东）", "money"),
    ("eps_ttm", "每股收益（TTM，供应商口径）", "per_share"),
    ("total_share", "期末总股本", "shares"),
    ("main_revenue", "主营收入", "money"),
    ("roe_avg", "平均净资产收益率", "pct"),
    ("net_margin", "净利率", "pct"),
    ("gross_margin", "毛利率", "pct"),
    ("liability_to_asset", "资产负债率", "pct"),
    ("current_ratio", "流动比率", "ratio"),
    ("cfo_to_or", "经营现金流 / 营收", "pct"),
    ("cfo_to_np", "经营现金流 / 净利润", "pct"),
)

#: 项目现阶段拿不到的字段，必须显式列出，而不是从面板里消失。
UNKNOWN_SPECS: tuple[tuple[str, str, str], ...] = (
    ("cfo_absolute", "经营活动现金流净额", "数据源只有比率，没有绝对额"),
    ("net_debt", "净债务", "数据源没有负债与货币资金明细"),
    ("parent_np_reported", "归母净利润（原文直接值）", "本地库未直接存储，只能用 EPS × 股本推算"),
    ("industry_median_pe", "行业中位数 PE", "没有历史行业分类，不能用当期快照回看"),
    ("restatement_version", "财报更正版本", "供应商不保留更正历史，无法还原当时版本"),
)

_DATE_CONFIDENCE_LABEL = {
    "exact": "公告日明确（供应商披露日）",
    "estimated": "按法定披露期限估计",
    "conservative": "无法确定，按更晚可用处理",
}


def _format_money(value: float) -> str:
    sign = "-" if value < 0 else ""
    amount = abs(value)
    if amount >= 1e8:
        return f"{sign}{amount / 1e8:,.2f} 亿元"
    if amount >= 1e4:
        return f"{sign}{amount / 1e4:,.2f} 万元"
    return f"{sign}{amount:,.2f} 元"


def _display(kind: str, value: float | None) -> str | None:
    if value is None or not math.isfinite(value):
        return None
    if kind == "money":
        return _format_money(value)
    if kind == "pct":
        return f"{value * 100:,.2f}%"
    if kind == "per_share":
        return f"{value:,.4f} 元/股"
    if kind == "shares":
        if abs(value) >= 1e8:
            return f"{value / 1e8:,.4f} 亿股"
        return f"{value:,.0f} 股"
    return f"{value:,.4f}"


def _readonly_connection(path: Path) -> sqlite3.Connection:
    # immutable=1 is wrong here (the file may have a WAL); mode=ro keeps us honest.
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    con.row_factory = sqlite3.Row
    return con


def _security(con: sqlite3.Connection, symbol: str) -> dict[str, Any] | None:
    row = con.execute(
        "SELECT symbol, name, board, ipo_date, out_date, is_delisted FROM pit_securities WHERE symbol=?",
        (symbol,),
    ).fetchone()
    return dict(row) if row else None


def _latest_facts(
    con: sqlite3.Connection, symbol: str, as_of: str, out_date: str | None
) -> dict[str, dict[str, Any]]:
    """同 ``PitStore.facts_as_of(period_not_after=out_date)``，但连接是只读的。"""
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
        (symbol, as_of, out_date, out_date),
    ).fetchall()
    return {row["field"]: dict(row) for row in rows}


def _pit_symbol(code: str) -> str:
    return f"{'sh' if code.startswith(('6', '9')) else 'sz'}.{code}"


def build_company_panel(
    code: str,
    *,
    as_of: str | None = None,
    db_path: Path | None = None,
    name_hint: str | None = None,
) -> dict[str, Any]:
    """Return a read-only facts panel for one six-digit A-share code.

    ``coverage`` is one of ``COVERED`` / ``UNCOVERED`` / ``UNAVAILABLE``. The last one
    means the research database itself could not be opened — the UI must show that,
    not an empty table that looks like "no data".
    """
    if not (len(code) == 6 and code.isdigit()):
        raise ValueError("股票代码必须是六位数字")

    today = as_of or date.today().isoformat()
    path = Path(db_path) if db_path else pit_db_path()
    symbol = _pit_symbol(code)
    base: dict[str, Any] = {
        "symbol": code,
        "pit_symbol": symbol,
        "name": name_hint,
        "as_of": today,
        "coverage": "UNCOVERED",
        "coverage_note": None,
        "period": None,
        "fields": [],
        "warnings": [],
        "model": {"pe_applicable": False, "reason": "本地未覆盖该标的", "prefill_eps": None},
        "source_note": "事实来自本地 PIT 研究库（BaoStock 抓取，公告日已与巨潮抽样核对）。",
    }
    if not path.exists():
        base["coverage"] = "UNAVAILABLE"
        base["coverage_note"] = "本地研究库不存在，无法读取财务事实。"
        base["warnings"].append("研究库未建立：可运行 research 构建命令后重试，或继续只用手工假设。")
        return base

    try:
        con = _readonly_connection(path)
    except sqlite3.Error as exc:
        base["coverage"] = "UNAVAILABLE"
        base["coverage_note"] = f"研究库无法打开：{type(exc).__name__}"
        return base

    try:
        security = _security(con, symbol)
        if security and not base["name"]:
            base["name"] = security["name"]
        facts = _latest_facts(con, symbol, today, security["out_date"] if security else None)
    except sqlite3.Error as exc:
        base["coverage"] = "UNAVAILABLE"
        base["coverage_note"] = f"研究库读取失败：{type(exc).__name__}"
        return base
    finally:
        con.close()

    if not facts:
        base["coverage_note"] = "本地 PIT 库未覆盖该代码（当前只回填了 42 只样本）。"
        base["warnings"].append(
            "没有该标的的财务事实。页面不会用行业均值或演示数据填充，只保留手工假设。"
        )
        return base

    period_end = max(item["period_end"] for item in facts.values())
    period_rows = [item for item in facts.values() if item["period_end"] == period_end]
    head = period_rows[0]
    base["coverage"] = "COVERED"
    base["period"] = {
        "end": period_end,
        "announced_at": head["announced_at"],
        "available_from": head["available_from"],
        "date_confidence": head["date_confidence"],
        "date_confidence_label": _DATE_CONFIDENCE_LABEL.get(
            head["date_confidence"], head["date_confidence"]
        ),
        "source": head["source"],
        "age_days": (date.fromisoformat(today) - date.fromisoformat(period_end)).days,
    }

    eps = (facts.get("eps_ttm") or {}).get("value")
    shares = (facts.get("total_share") or {}).get("value")
    derived_parent = None
    if eps is not None and shares is not None:
        derived_parent = float(eps) * float(shares)

    fields: list[dict[str, Any]] = []
    for key, label, kind in FIELD_SPECS:
        if key == "parent_net_profit":
            value = derived_parent
            fields.append(
                {
                    "key": key,
                    "label": label,
                    "value": value,
                    "display": _display(kind, value),
                    "unit": "元",
                    "kind": "derived" if value is not None else "unknown",
                    "note": "由 EPS（TTM）× 期末总股本推算；股本变动年份与原文差异可达 12%",
                }
            )
            continue
        row = facts.get(key)
        value = row["value"] if row else None
        fields.append(
            {
                "key": key,
                "label": label,
                "value": value,
                "display": _display(kind, value),
                "unit": row["unit"] if row else "",
                "kind": "fact" if value is not None else "unknown",
                "note": "合并口径，不能当归母" if key == "net_profit" else None,
            }
        )
    for key, label, reason in UNKNOWN_SPECS:
        fields.append(
            {
                "key": key,
                "label": label,
                "value": None,
                "display": None,
                "unit": "",
                "kind": "unknown",
                "note": reason,
            }
        )

    base["fields"] = fields

    warnings = [
        "财报更正与撤回没有历史版本：无法确认这是首次披露的数值，还是后来更正的数值。",
    ]
    age_days = base["period"]["age_days"]
    if age_days > 540:
        warnings.append(f"最近报告期距今 {age_days} 天，基本面可能已经变化，不能当作当期事实。")
    if security and security.get("is_delisted"):
        warnings.append(
            f"该标的已于 {security.get('out_date') or '未知日期'} 退市；面板只展示退市前报告期，"
            "退市后的三板披露已过滤。"
        )
    if head["date_confidence"] != "exact":
        warnings.append("公告日不是精确日期，实际可用时间可能更晚。")
    base["warnings"] = warnings

    pe_applicable = bool(eps and eps > 0 and derived_parent and derived_parent > 0)
    base["model"] = {
        "pe_applicable": pe_applicable,
        "reason": None if pe_applicable else "最近报告期每股收益或归母利润为负，PE 模型不适用",
        "prefill_eps": float(eps) if pe_applicable else None,
        "eps_note": "EPS 为 TTM、供应商口径；直接填入基准情景前请确认与你的假设口径一致。",
    }
    return base
