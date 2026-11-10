"""Explainable value screens: public data, read-only PIT, no ledger writes.

Signals order research work, never investments. Missing coverage is not a negative
screen. Financials are same-provider, same-period and released before the quote day.
The legacy entry point remains; momentum ranking is retired.
"""
from __future__ import annotations

import copy
import json
import math
import sqlite3
import sys
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from investment_os.research import feed, radar_store
from investment_os.research.paths import pit_db_path

CN = ZoneInfo("Asia/Shanghai")
RULE_VERSION = "value-screen-3"
PRIORITY_LIMIT = 10
MAX_QUOTE_AGE_DAYS = 4
MAX_REPORT_AGE_DAYS = 200
PB_CEILING = 1.0
PE_CEILING = 15.0
# 任务书 §1 的另外两个方向。数值是可审计的试行参数，不是回测出的最优值。
GROWTH_PE_CEILING = 30.0   # C 类：合理估值上限
GROWTH_MIN = 0.15          # C 类：归母同比下限
#: 同比超过这个数，大概率是低基数或一次性收益，不当作「可持续成长」。
BASE_EFFECT_GROWTH = 1.50
DECLINE_MAX = -0.20        # B 类：利润明显下滑
PB_CEILING_B = 1.5         # B 类：仍需资产折价作安全边
SMALL_CAP_CNY = 5e9
LOW_TURNOVER_PCT = 1.0
MIN_AMOUNT_CNY = 1e6
SOURCE = "东方财富数据中心（供应商口径，未经财报原文逐项核验）"
METHOD = (
    "三类研究线索：A 折价（0<PB≤1，或 0<PE(TTM)≤15 且现金流/归母≥0.8）；"
    "C 合理估值成长（15<PE(TTM)≤30、归母同比≥15%、现金流/归母≥0.8）；"
    "B 周期/景气下行待确认（归母同比≤-20%，仍盈利且经营现金流为正、PB≤1.5）。"
    "初筛数量不等于展示数量，不预测收益。"
)
PRIORITY_METHOD = (
    "优先列表最多10只：先过质量门（排除 ST/亏损/现金流非正、估值或财务缺数、行业模型不适用、成交额<100万元），"
    "再按 A/C/B 三类轮流取各自最好的一只，直到 10 只或取完——不预设每类名额，也不为凑数降门槛。"
    "类别内排序：A 按现金覆盖 min(经营现金流/归母,1) 再按 max(PB/1,PE/15) 由小到大；"
    "C 按 PE/30 由小到大再按同比增速由高到低；B 按现金覆盖再按 PB。"
    "仅为可复算的研究顺序，非收益模型；资产质量、负债与关联交易仍待人工核实。"
)
_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def market_rows(report, columns, condition):
    """Bounded stable pagination; incomplete data must not look complete."""
    rows = []
    for page in range(1, 21):
        params = dict(reportName=report, columns=columns, filter=condition,
                      pageSize=500, pageNumber=page, sortColumns="SECURITY_CODE", sortTypes="1")
        payload = json.loads(feed._fetch(_URL + "?" + urlencode(params), timeout=8, retries=0))
        result = payload.get("result")
        if payload.get("code") == 9201 and result is None:
            return []
        if payload.get("success") is not True or not isinstance(result, dict):
            raise RuntimeError("公开数据源未返回有效结果")
        rows.extend(result.get("data") or [])
        if page >= int(result.get("pages") or 0):
            if result.get("count") is None or len(rows) != result["count"]:
                raise RuntimeError("公开数据分页数量不完整")
            if len({r.get("SECURITY_CODE") for r in rows}) != len(rows):
                raise RuntimeError("公开数据分页存在重复代码")
            return rows
    raise RuntimeError("公开数据超过单轮10000条上限")


def read_securities(path: Path):
    # PitStore.__init__ creates tables, so use a read-only connection directly.
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute("SELECT * FROM pit_securities")]


def expected_period(today):
    choices = [date(y, m, d) for y in (today.year - 1, today.year)
               for m, d in ((3, 31), (6, 30), (9, 30), (12, 31))]
    return max(p for p in choices if p + timedelta(days=65 if p.month == 6 else 121 if p.month == 12 else 32) < today)


def financial_map(rows, period, quote_day):
    out = {}
    for row in rows:
        notice = day(row.get("NOTICE_DATE"))
        report = day(row.get("REPORTDATE") or row.get("REPORT_DATE"))
        source = str(row.get("source", SOURCE)).lower()
        if report == period and notice and report < notice < quote_day and not row.get("is_demo") and not any(x in source for x in ("demo", "fixture", "offline")):
            out[row["SECURITY_CODE"]] = row
    return out


def screen_rows(valuations, quotes, securities, profits, prior_profits, cashflows, *, today, period, prior_period, source_errors=(), yoy_profits=None, yoy_period=None):
    """Pure screen. Tests supply adversarial records without network or real data.

    Three approved research directions, not one: A 折价 (cheap and still earning),
    B 周期/景气下行待确认 (profit fell but the company still earns and still generates
    cash), C 合理估值成长 (growing, valuation still leaves room). A single low-PB sort is
    what made every day look identical; the class tag is what makes the list explainable.
    """
    master = {s["symbol"].replace(".", ""): s for s in securities}
    counts, excluded, candidates, dates = Counter(), [], [], []
    for value in valuations:
        code = str(value.get("SECURITY_CODE", ""))
        exchange = str(value.get("SECUCODE", "")).split(".")[-1].lower()
        symbol = exchange + code
        sec, q = master.get(symbol), quotes.get(symbol)
        volume = number(q.volume) if q else None
        amount = number(q.amount_cny) if q else None
        turnover = number(q.turnover_rate) if q else None
        quote_day = day(value.get("TRADE_DATE"))
        try:
            trade_day = datetime.strptime(q.as_of, "%Y%m%d%H%M%S").date() if q else None
        except (TypeError, ValueError):
            trade_day = None
        reason = None
        if exchange not in ("sh", "sz") or not code.isascii() or not code.isdigit() or len(code) != 6 or value.get("SECUCODE", "").split(".")[0] != code or code[:3] not in ("600", "601", "603", "605", "688", "689", "000", "001", "002", "003", "300", "301", "302"):
            reason = "非本轮沪深A股范围"
        elif not sec or not day(sec.get("ipo_date")):
            reason = "上市状态未核验"
        elif sec.get("is_delisted") or sec.get("out_date") or day(sec["ipo_date"]) > today:
            reason = "退市或尚未上市"
        elif not quote_day or quote_day > today or (today - quote_day).days > MAX_QUOTE_AGE_DAYS:
            reason = "估值快照过期或日期无效"
        elif any(t in str(value.get("source", SOURCE)).lower() for t in ("demo", "fixture", "offline")) or value.get("is_demo"):
            reason = "演示或离线数据"
        elif not q or not trade_day or trade_day < quote_day or trade_day > today or (trade_day - quote_day).days > MAX_QUOTE_AGE_DAYS or not math.isfinite(q.price or math.nan):
            reason = "行情缺失、过期或日期无效"
        elif q.tradable_price is None or volume is None or volume <= 0 or amount is None or amount <= 0:
            reason = "停牌、无成交或可交易性未知"
        elif number(value.get("CLOSE_PRICE")) is None or number(value["CLOSE_PRICE"]) <= 0 or number(q.price if trade_day == quote_day else q.prev_close) is None or abs((q.price if trade_day == quote_day else q.prev_close) / number(value["CLOSE_PRICE"]) - 1) > .02:
            reason = "两源参考价不一致"
        if reason:
            counts[reason] += 1
            if len(excluded) < 20:
                excluded.append({"symbol": code, "reason": reason})
            continue
        counts["tradable"] += 1
        dates.append(quote_day.isoformat())
        profit = financial_map(profits.get(code, []), period, quote_day).get(code, {})
        prior = financial_map(prior_profits.get(code, []), prior_period, quote_day).get(code, {})
        cash = financial_map(cashflows.get(code, []), period, quote_day).get(code, {})
        yoy = (
            financial_map(yoy_profits.get(code, []), yoy_period, quote_day).get(code, {})
            if yoy_profits and yoy_period else {}
        )
        np, prior_np, cfo = number(profit.get("PARENT_NETPROFIT")), number(prior.get("PARENT_NETPROFIT")), number(cash.get("NETCASH_OPERATE"))
        np_yoy = number(yoy.get("PARENT_NETPROFIT"))
        if (today - period).days > MAX_REPORT_AGE_DAYS:
            np = cfo = np_yoy = None
        if np is not None and cfo is not None:
            counts["financial_covered"] += 1
        # Same quarter last year, so "增长" is a like-for-like comparison. Comparing Q3
        # cumulative against the previous full year would be a different question.
        growth = (np / np_yoy - 1) if (np is not None and np_yoy is not None and np_yoy > 0 and np > 0) else None
        cash_cover = (cfo / np) if (cfo is not None and np is not None and np > 0) else None
        pb, pe, cap = number(value.get("PB_MRQ")), number(value.get("PE_TTM")), number(value.get("TOTAL_MARKET_CAP"))
        industry = value.get("BOARD_NAME") or "UNKNOWN"
        specialist = any(x in industry for x in ("半导体", "软件", "生物", "医药", "医疗"))
        financial = any(x in industry for x in ("银行", "保险", "证券", "金融"))
        is_st = "ST" in q.name.upper()
        reasons = []
        if pb is not None or pe is not None:
            counts["valuation_covered"] += 1

        # ---- 线索（signals）与归类（class）分开算。
        # 线索决定「这只股票为什么值得看一眼」，风险/亏损的票也要留下线索，否则页面上
        # 只剩通过质量门的十只，用户看不到被排除的理由。归类只决定它进不进优先名单。
        deeply_cheap = pb is not None and 0 < pb <= PB_CEILING
        cheap_earnings = (pe is not None and 0 < pe <= PE_CEILING and np is not None and np > 0
                          and cash_cover is not None and cash_cover >= .8)
        growth_story = (pe is not None and PE_CEILING < pe <= GROWTH_PE_CEILING and growth is not None
                        and growth >= GROWTH_MIN and cash_cover is not None and cash_cover >= .8)
        downturn_story = (growth is not None and growth <= DECLINE_MAX and np is not None and np > 0
                          and cfo is not None and cfo > 0 and (pb is None or pb <= PB_CEILING_B))

        if deeply_cheap and not specialist:
            reasons.append(f"资产折价线索：供应商PB {pb:.2f}≤1；净资产质量尚待核实")
        if cheap_earnings and not specialist and not financial:
            reasons.append(f"盈利/现金流线索：PE(TTM) {pe:.2f}；两期归母为正，本期经营现金流/归母 {cash_cover:.2f}")
        if growth_story and not specialist and not financial:
            if growth > BASE_EFFECT_GROWTH:
                reasons.append(
                    f"增长异常待核实：归母同比 {growth:+.0%}、PE(TTM) {pe:.1f}；"
                    "很可能是低基数或一次性收益，不作成长结论"
                )
            else:
                reasons.append(
                    f"合理估值成长线索：PE(TTM) {pe:.1f}（15–30）、归母同比 {growth:+.0%}、现金流/归母 {cash_cover:.2f}"
                )
        if downturn_story and not specialist and not financial:
            reasons.append(
                f"周期/景气下行待确认：归母同比 {growth:+.0%}，仍盈利且经营现金流为正"
                + (f"，PB {pb:.2f}" if pb is not None else "")
            )
        if cap is not None and 0 < cap <= SMALL_CAP_CNY and turnover is not None and 0 < turnover <= LOW_TURNOVER_PCT and amount >= MIN_AMOUNT_CNY:
            reasons.append("低关注线索：总市值≤50亿元、当日换手≤1%；不等于长期低迷或已证实被忽视")

        # 任务书 §1 的 A/B/C 三个方向 + 两个「不进自动排序」的标记。
        if specialist or financial:
            klass = "M"          # 行业模型不适用 → 人工研究
        elif is_st or (np is not None and np <= 0) or (cfo is not None and cfo <= 0) or (pe is not None and pe < 0) or (pb is not None and pb < 0):
            klass = "X"          # 价值陷阱/风险，挡在优先名单之外
        elif deeply_cheap or cheap_earnings:
            klass = "A"
        elif growth_story:
            # 同比几百个百分点多半是低基数或卖资产，不能当「成长」卖给人看。
            klass = "C" if growth <= BASE_EFFECT_GROWTH else "G"
        elif downturn_story:
            klass = "B"
        else:
            klass = None
        if not reasons:
            counts["no_signal"] += 1
            continue
        risks = ["低估值可能反映资产减值、负债或治理问题；关联交易与保守资产价值 UNKNOWN",
                 "公告事件/长期价格低迷未接通；不能认定市场过度反应",
                 "财报更正历史不可还原；本轮不作历史回测或收益有效性证明"]
        trap = klass == "X"
        if is_st:
            risks.insert(0, "ST/治理风险：不假设可恢复，存在退市与交易限制风险")
        if (np is not None and np <= 0) or (pe is not None and pe < 0):
            risks.insert(0, "价值陷阱风险：亏损；低PB不代表便宜")
        if not financial and cfo is not None and cfo <= 0:
            risks.insert(0, "价值陷阱风险：本期经营现金流非正，盈利缺少现金支撑")
        if pb is not None and pb <= 0:
            risks.insert(0, "净资产口径需核实：非正PB不适用资产折价模型")
        if amount < MIN_AMOUNT_CNY:
            risks.insert(0, "流动性很低，退出困难；没有因此加分")
        if specialist:
            risks.insert(0, "行业模型不适用：传统PE/PB不作入选依据，需人工研究")
        if financial:
            risks.append("金融业现金流不可套用一般企业标准")
        if klass == "B":
            risks.insert(0, "利润下滑不等于周期见底：产品价差、库存与行业供需证据尚未接通，需人工确认")
        if klass == "A" and growth is not None and growth <= DECLINE_MAX:
            risks.insert(0, f"利润同比 {growth:+.0%}：便宜可能来自盈利下滑，需先判断是周期还是结构性问题")
        if klass == "C":
            risks.append("增长质量未核实：单期同比不能证明增长可持续，也可能来自一次性收益")
        if klass == "G":
            risks.insert(0, f"增速异常（同比 {growth:+.0%}）：低基数或一次性收益的可能性高，不能当成长股研究")
        unknown = [label for label, n in (("本期归母净利润", np), ("同报告期经营现金流", cfo), ("对照期归母净利润", prior_np), ("上年同期归母净利润", np_yoy), ("PB", pb), ("PE(TTM)", pe)) if n is None]
        if unknown:
            risks.append("UNKNOWN：" + "、".join(unknown))
        status = (
            "VALUE_TRAP_RISK" if trap
            else "NEEDS_CONFIRMATION" if klass in ("B", "G")
            else "WATCH_EARLY" if klass in ("A", "C")
            else "INSUFFICIENT_EVIDENCE"
        )
        candidates.append(dict(
            symbol=code, name=q.name, score=len(reasons) / 3, signals=reasons,
            price=number(value["CLOSE_PRICE"]), data_as_of=quote_day.isoformat(),
            quote_time=q.as_of, source=SOURCE + "；腾讯财经（同日价或随后交易日昨收交叉核对；成交另列行情时间）",
            pb=pb, pe_ttm=pe, total_cap=cap, turnover=turnover, amount=amount,
            industry=industry, parent_profit=np, operating_cashflow=cfo, prior_parent_profit=prior_np,
            earnings_growth=growth, cash_coverage=cash_cover,
            candidate_class=klass, status=status,
            financial_period=period.isoformat() if profit or cash else None,
            prior_period=prior_period.isoformat() if prior else None,
            yoy_period=yoy_period.isoformat() if (yoy and yoy_period) else None,
            profit_notice=profit.get("NOTICE_DATE"), cashflow_notice=cash.get("NOTICE_DATE"),
            quality="价值陷阱风险" if trap else "证据不足" if unknown or specialist else "待人工核验",
            risk="；".join(risks), thesis="；".join(reasons),
            invalidation="公告或原文否定财务口径、重大减值/负债/治理恶化、流动性不足，均应重新核查",
            tradable={"status": "最近行情有成交（不保证可成交）", "note": "不等于下一交易日可交易；涨跌停/ST限制需人工核实"},
            rule_version=RULE_VERSION, is_demo=False,
        ))
    candidates.sort(key=lambda r: (-len(r["signals"]), r["symbol"]))
    for rank, row in enumerate(candidates, 1):
        row["rank"] = rank
    excluded_counts = {k: v for k, v in counts.items() if k not in ("tradable", "financial_covered", "valuation_covered", "no_signal")}
    return dict(available=True, status="READY", rule_version=RULE_VERSION, as_of=max(dates) if dates else None,
                computed_at=datetime.now(CN).isoformat(timespec="seconds"), candidates=candidates,
                risk_note="仅为研究线索，不是买入建议。人工确认才进入待研究列表。",
                coverage=dict(market_total=None, source_records=len(valuations), universe_size=len(securities),
                              listed=sum(not s.get("is_delisted") and not s.get("out_date") for s in securities),
                              tradable=counts["tradable"], financial_covered=counts["financial_covered"],
                              valuation_covered=counts["valuation_covered"], eligible=len(candidates),
                              no_signal=counts["no_signal"], excluded=sum(excluded_counts.values()),
                              excluded_reasons=excluded_counts, excluded_sample=excluded,
                              master_as_of=max((s.get("fetched_at", "") for s in securities), default=None),
                              coverage_note="按公开源全量沪深估值记录扫描，不限成交额前400名。全市场法定总数 UNKNOWN；北交所未覆盖；上市状态依赖本地证券主数据，快照后新增上市未核验则排除。财务缺失不能解释为没有机会。",
                              method=METHOD, source_errors=list(source_errors)))


def prioritize_board(board):
    """Apply evidence/risk gates, then pick across the three approved directions.

    The raw screen stays broad. Only comparable, financially supported rows reach the
    manual-review shortlist; counts partition raw matches and missing-field counts are
    kept separate because they can overlap.

    Selection is round-robin over A/C/B (best of each class in turn) rather than a flat
    sort. A flat sort on a single metric is exactly what made every day return the same
    ten deep-value names; a quota would be the opposite mistake (filling a class that has
    nothing). Round-robin needs no quota and still empties a class that has no candidates.
    """
    board = copy.deepcopy(board)
    rejected, missing, eligible = Counter(), Counter(), []
    required = {
        "A": ("pb", "pe_ttm", "total_cap", "parent_profit", "prior_parent_profit", "operating_cashflow", "amount"),
        "C": ("pe_ttm", "total_cap", "parent_profit", "operating_cashflow", "amount", "earnings_growth"),
        "B": ("total_cap", "parent_profit", "operating_cashflow", "amount", "earnings_growth"),
    }
    for row in board["candidates"]:
        klass = row.get("candidate_class")
        fields = {key: number(row.get(key)) for key in (
            "pb", "pe_ttm", "total_cap", "parent_profit", "prior_parent_profit",
            "operating_cashflow", "amount", "earnings_growth")}
        # Only the fields the row's own direction needs: listing "earnings_growth missing"
        # on every A-class row would be noise, not a diagnosis.
        for key in required.get(klass, tuple(fields)):
            if fields[key] is None:
                missing[key] += 1
        industry = row.get("industry", "UNKNOWN")
        ratio = None
        ratio_invalid = False
        if fields["operating_cashflow"] is not None and fields["parent_profit"] is not None and fields["parent_profit"] > 0:
            raw = fields["operating_cashflow"] / fields["parent_profit"]
            if math.isfinite(raw):
                ratio = raw
            else:
                ratio_invalid = True
        reason = None
        if klass == "X" or row.get("quality") == "价值陷阱风险" or "ST" in row["name"].upper():
            reason = "ST、亏损或现金流等明确风险"
        elif klass == "G":
            reason = "增速异常或低基数，需人工核实后再研究"
        elif klass not in ("A", "C", "B") or industry == "UNKNOWN" or any(x in industry for x in ("银行", "保险", "证券", "金融", "半导体", "软件", "生物", "医药", "医疗")):
            reason = "行业未知或优先比较模型不适用，需人工研究"
        elif any(fields[key] is None for key in required[klass]):
            reason = "优先比较所需财务或估值字段缺失"
        elif fields["amount"] < MIN_AMOUNT_CNY:
            reason = "成交过低，退出风险较高"
        elif fields["total_cap"] <= 0 or fields["parent_profit"] <= 0:
            reason = "盈利或市值口径非正"
        elif klass == "A" and any(fields[k] is not None and fields[k] <= 0 for k in ("pb", "pe_ttm", "prior_parent_profit")):
            reason = "盈利、净资产或估值口径非正"
        elif ratio_invalid:
            reason = "现金流与利润比率无效，口径需核实"
        elif klass in ("A", "C") and (ratio is None or ratio < .8):
            reason = "同报告期现金流对盈利支撑不足"
        elif klass == "A" and not (0 < fields["pb"] <= PB_CEILING or 0 < fields["pe_ttm"] <= PE_CEILING):
            reason = "仅低关注线索，缺少本轮估值依据"
        elif klass == "C" and not (PE_CEILING < fields["pe_ttm"] <= GROWTH_PE_CEILING):
            reason = "估值不在成长区间，口径需核实"
        if reason:
            rejected[reason] += 1
            continue
        evidence = {"cash_coverage": ratio, "earnings_growth": fields["earnings_growth"]}
        if klass == "A":
            evidence["valuation_distance"] = max(
                fields["pb"] / PB_CEILING if fields["pb"] > 0 else 99,
                fields["pe_ttm"] / PE_CEILING if fields["pe_ttm"] > 0 else 99)
        elif klass == "C":
            evidence["valuation_distance"] = fields["pe_ttm"] / GROWTH_PE_CEILING
        else:
            evidence["valuation_distance"] = (fields["pb"] / PB_CEILING_B) if fields["pb"] and fields["pb"] > 0 else 99
        row["priority_evidence"] = evidence
        eligible.append(row)

    def rank_key(row):
        evidence = row["priority_evidence"]
        klass = row["candidate_class"]
        if klass == "A":
            return (-min(evidence["cash_coverage"] or 0, 1), evidence["valuation_distance"],
                    -row["amount"], row["symbol"])
        if klass == "C":
            # 按增速优先，而不是按 PE 升序：按 PE 升序会把刚过 15 倍线的票全捞出来，
            # 等于再选一遍 A 类的落选者，成长这个方向就失去意义。
            return (-(evidence["earnings_growth"] or 0), evidence["valuation_distance"],
                    -row["amount"], row["symbol"])
        return (-min(evidence["cash_coverage"] or 0, 1), evidence["valuation_distance"],
                -row["amount"], row["symbol"])

    queues = {klass: sorted((r for r in eligible if r["candidate_class"] == klass), key=rank_key)
              for klass in ("A", "C", "B")}
    selected = []
    depth = {klass: 0 for klass in queues}
    while len(selected) < PRIORITY_LIMIT and any(depth[k] < len(queues[k]) for k in queues):
        for klass in ("A", "C", "B"):
            if len(selected) >= PRIORITY_LIMIT:
                break
            if depth[klass] < len(queues[klass]):
                selected.append(queues[klass][depth[klass]])
                depth[klass] += 1

    class_label = {"A": "A 折价且仍能赚钱", "C": "C 合理估值成长", "B": "B 周期/景气下行待确认"}
    for rank, row in enumerate(selected, 1):
        evidence = row["priority_evidence"]
        klass = row["candidate_class"]
        row["rank"] = rank
        if klass == "A":
            detail = (f"PB {row['pb']:.2f}、PE {row['pe_ttm']:.2f}，现金流/归母 {evidence['cash_coverage']:.2f}，"
                      f"综合估值距离 {evidence['valuation_distance']:.3f}")
        elif klass == "C":
            detail = (f"PE {row['pe_ttm']:.2f}（上限 30）、归母同比 {row['earnings_growth']:+.0%}、"
                      f"现金流/归母 {evidence['cash_coverage']:.2f}")
        else:
            detail = (f"归母同比 {row['earnings_growth']:+.0%}、仍盈利且现金流为正、"
                      f"PB {row['pb'] if row['pb'] is not None else float('nan'):.2f}")
        row["priority_reason"] = (
            f"研究顺序{rank}/{len(selected)}（{class_label[klass]}，本类第 {depth[klass]} 位之前入选）：{detail}；"
            "通过已接通字段的质量门，不表示净资产质量、负债或治理风险已经核实；"
            "卖压来源/原因未证实，不判断爆仓。")
    board["candidates"] = selected
    board["coverage"].update(priority_eligible=len(eligible), priority_rejected=sum(rejected.values()),
        priority_rejected_reasons=dict(rejected), priority_missing_fields=dict(missing),
        displayed=len(selected), deferred=max(0, len(eligible) - len(selected)),
        priority_limit=PRIORITY_LIMIT, priority_method=PRIORITY_METHOD,
        class_counts={klass: len(rows) for klass, rows in queues.items()},
        class_displayed={klass: sum(1 for r in selected if r["candidate_class"] == klass) for klass in queues})
    return board


def build_value_board(*, today=None, db_path=None):
    today = today or datetime.now(CN).date()
    securities = read_securities(Path(db_path) if db_path else pit_db_path())
    valuations = []
    for lag in range(MAX_QUOTE_AGE_DAYS + 1):
        target = today - timedelta(days=lag)
        valuations = market_rows("RPT_VALUEANALYSIS_DET", "SECURITY_CODE,SECUCODE,BOARD_NAME,TRADE_DATE,PE_TTM,PB_MRQ,TOTAL_MARKET_CAP,CLOSE_PRICE", f"(TRADE_DATE='{target}')")
        if valuations:
            break
    if not valuations:
        raise RuntimeError("最近四天没有可用估值快照，不能解释为零候选")
    symbols = [r["SECUCODE"].split(".")[-1].lower() + r["SECURITY_CODE"] for r in valuations]
    quotes = feed.batch_quotes(symbols, timeout=6, retries=0)
    period = expected_period(today)
    prior_period = date(period.year - 1, 12, 31)
    # Same quarter last year: a like-for-like base for 同比, which the C/B directions need.
    # Quarter ends only, so subtracting a year can never land on 02-29.
    yoy_period = date(period.year - 1, period.month, period.day)
    source_errors = []

    def disclosures(report, columns, p, date_key):
        try:
            rows = market_rows(report, columns, f"({date_key}='{p}')(SECURITY_TYPE_CODE=\"058001001\")")
        except Exception as exc:
            source_errors.append(f"{p}财务数据未连接（{type(exc).__name__}）；对应字段 UNKNOWN")
            return {}
        return {r["SECURITY_CODE"]: [r] for r in rows}

    cols = "SECURITY_CODE,REPORTDATE,NOTICE_DATE,PARENT_NETPROFIT"
    profits = disclosures("RPT_LICO_FN_CPD", cols, period, "REPORTDATE")
    prior = disclosures("RPT_LICO_FN_CPD", cols, prior_period, "REPORTDATE")
    yoy = disclosures("RPT_LICO_FN_CPD", cols, yoy_period, "REPORTDATE")
    cash = disclosures("RPT_DMSK_FN_CASHFLOW", "SECURITY_CODE,REPORT_DATE,NOTICE_DATE,NETCASH_OPERATE", period, "REPORT_DATE")
    return prioritize_board(screen_rows(valuations, quotes, securities, profits, prior, cash,
                       today=today, period=period, prior_period=prior_period, source_errors=source_errors,
                       yoy_profits=yoy, yoy_period=yoy_period))


#: A board younger than this is served from disk instead of re-downloading the market.
#: The 19:00 scheduler, not the page view, is what keeps it current.
SNAPSHOT_TTL_SECONDS = 6 * 3600

#: Serialises every scan: the 19:00 slot, a catch-up and the button share one engine and
#: must never write two snapshots for the same moment.
_EXEC_LOCK = threading.Lock()


def _board_age_seconds(board, reference=None):
    stamp = (board or {}).get("computed_at") or (board or {}).get("saved_at")
    try:
        moment = datetime.fromisoformat(str(stamp))
    except (TypeError, ValueError):
        return None
    now = reference or datetime.now(CN)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=CN)
    return max(0.0, (now - moment).total_seconds())


def _building():
    return {"status": "BUILDING", "available": False, "candidates": [],
            "reason": "正在核对公开估值、成交与财报数据"}


def execute_scan(*, trigger="manual", planned_at=None, builder=None):
    """Run exactly one scan and persist the outcome. Never raises for a data failure.

    ``trigger`` is recorded verbatim (``auto`` / ``catchup`` / ``manual`` / ``page``) so the
    UI and the run log can tell a scheduled run from a button press. ``planned_at`` keeps
    the slot the scheduler meant to hit, which is what makes a catch-up auditable.
    """
    if not _EXEC_LOCK.acquire(blocking=False):
        return {"status": "BUSY", "available": False, "candidates": [],
                "reason": "已有一次扫描在进行中，本次未重复执行",
                "run": {"status": "BUSY", "trigger": trigger, "planned_at": planned_at}}
    started = datetime.now(CN)
    previous = radar_store.load_latest()
    previous_success = radar_store.last_success()
    run = {
        "run_id": f"{started:%Y%m%dT%H%M%S}-{trigger}",
        "trigger": trigger,
        "planned_at": planned_at,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": None,
        "status": "RUNNING",
        "rule_version": RULE_VERSION,
        "data_day": None,
        "idempotency_key": None,
        "candidate_count": 0,
        "duplicate": False,
        "no_new_data": None,
        "error": None,
    }
    board = None
    try:
        board = (builder or build_value_board)()
        board = radar_store.merge_history(board, previous)
        run.update(status="SUCCESS", data_day=board.get("as_of"),
                   rule_version=board.get("rule_version") or RULE_VERSION)
        run["idempotency_key"] = radar_store.idempotency_key(run["data_day"], run["rule_version"])
        run["candidate_count"] = len(board.get("candidates") or [])
        run["no_new_data"] = bool(previous_success and previous_success.get("data_day") == run["data_day"])
        run["duplicate"] = bool(
            previous
            and previous.get("as_of") == run["data_day"]
            and previous.get("rule_version") == run["rule_version"]
        )
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI, never faked
        # Only the exception type reaches the UI and the run log: provider messages can
        # carry local paths or request URLs, and a scan failure is not a debugging console.
        # The full text goes to stderr, which the desktop shell already collects in
        # bridge.log, so a real failure is still diagnosable on this machine.
        print(f"radar scan failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        run.update(status="FAILED", error=type(exc).__name__)
        board = None
    finally:
        finished = datetime.now(CN)
        run["finished_at"] = finished.isoformat(timespec="seconds")
        run["elapsed_seconds"] = round((finished - started).total_seconds(), 1)
        _EXEC_LOCK.release()

    if board is not None:
        board["run"] = run
        try:
            radar_store.save_latest(board)
        except OSError as exc:
            run["error"] = f"快照保存失败（{type(exc).__name__}）；本轮结果仍在内存中"
    else:
        board = {"status": "FAILED", "available": False, "candidates": [],
                 "reason": f"筛选数据未连接（{str(run['error']).split(':')[0]}）。"
                           "稍后可手动重试，不代表没有机会。",
                 "run": run}
    try:
        radar_store.append_run(run)
    except OSError:
        pass
    return board


class ScannerService:
    """One finite on-demand worker: serve the persisted board first, rescan on demand."""
    def __init__(self, builder=build_value_board):
        self.builder = builder
        self.lock = threading.Lock()
        self.result = None
        self.running = False
        self.finished = 0.0

    def get(self, *, refresh=False):
        with self.lock:
            if self.result is None:
                stored = radar_store.load_latest()
                if stored is not None:
                    age = _board_age_seconds(stored)
                    if age is not None and age <= SNAPSHOT_TTL_SECONDS:
                        self.result = stored
                        self.finished = time.monotonic() - age
            stale = self.result is None or time.monotonic() - self.finished > SNAPSHOT_TTL_SECONDS
            if not self.running and (refresh or stale):
                self.running = True
                trigger = "manual" if refresh else "page"
                threading.Thread(target=self._run, args=(trigger, None), daemon=True,
                                 name="value-screen").start()
            if self.running:
                return _building()
            return copy.deepcopy(self.result)

    def _run(self, trigger="page", planned_at=None):
        result = execute_scan(trigger=trigger, planned_at=planned_at, builder=self.builder)
        with self.lock:
            self.result, self.running, self.finished = result, False, time.monotonic()


SERVICE = ScannerService()


def compute_candidates(*, store, dataset, top_n=8, persist=True):
    """Legacy signature: share the finite worker, never block a market rebuild.

    Network/PIT failure belongs to the opportunity board, not the unrelated market
    and experiment snapshot. Only the new opportunity page consumes the new rows.
    """
    return SERVICE.get()
