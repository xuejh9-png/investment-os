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
RULE_VERSION = "value-screen-2"
PRIORITY_LIMIT = 10
MAX_QUOTE_AGE_DAYS = 4
MAX_REPORT_AGE_DAYS = 200
PB_CEILING = 1.0
PE_CEILING = 15.0
SMALL_CAP_CNY = 5e9
LOW_TURNOVER_PCT = 1.0
MIN_AMOUNT_CNY = 1e6
SOURCE = "东方财富数据中心（供应商口径，未经财报原文逐项核验）"
METHOD = "初筛任一线索：0<PB≤1；或0<PE(TTM)≤15且两期盈利为正、同报告期经营现金流/归母利润≥0.8；或总市值≤50亿元且换手≤1%。成交额<100万元不作低关注利好。初筛数量不等于优先展示数量，不预测收益。"
PRIORITY_METHOD = "优先列表最多10只：先排除ST/亏损等明确风险、财务/估值缺失、行业模型不适用、现金支撑不足、成交额<100万元和仅低关注无估值依据。余者先按现金覆盖min(经营现金流/归母,1)降序，再按max(PB/1,PE/15)升序（两种估值中较弱的一项），再按两项之和、成交额降序、代码排序。现金覆盖超过1不继续加分。仅为可复算的研究顺序，非收益模型；资产质量、负债和关联交易仍待人工核实。"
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


def screen_rows(valuations, quotes, securities, profits, prior_profits, cashflows, *, today, period, prior_period, source_errors=()):
    """Pure screen. Tests supply adversarial records without network or real data."""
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
        np, prior_np, cfo = number(profit.get("PARENT_NETPROFIT")), number(prior.get("PARENT_NETPROFIT")), number(cash.get("NETCASH_OPERATE"))
        if (today - period).days > MAX_REPORT_AGE_DAYS:
            np = cfo = None
        if np is not None and cfo is not None:
            counts["financial_covered"] += 1
        pb, pe, cap = number(value.get("PB_MRQ")), number(value.get("PE_TTM")), number(value.get("TOTAL_MARKET_CAP"))
        industry = value.get("BOARD_NAME") or "UNKNOWN"
        specialist = any(x in industry for x in ("半导体", "软件", "生物", "医药", "医疗"))
        financial = any(x in industry for x in ("银行", "保险", "证券", "金融"))
        reasons = []
        if pb is not None or pe is not None:
            counts["valuation_covered"] += 1
        if not specialist and pb is not None and 0 < pb <= PB_CEILING:
            reasons.append(f"资产折价线索：供应商PB {pb:.2f}≤1；净资产质量尚待核实")
        if not specialist and not financial and pe is not None and 0 < pe <= PE_CEILING and np is not None and np > 0 and prior_np is not None and prior_np > 0 and cfo is not None and cfo / np >= .8:
            reasons.append(f"盈利/现金流线索：PE(TTM) {pe:.2f}；两期归母为正，本期经营现金流/归母 {cfo / np:.2f}")
        if cap is not None and 0 < cap <= SMALL_CAP_CNY and turnover is not None and 0 < turnover <= LOW_TURNOVER_PCT and amount >= MIN_AMOUNT_CNY:
            reasons.append("低关注线索：总市值≤50亿元、当日换手≤1%；不等于长期低迷或已证实被忽视")
        if not reasons:
            counts["no_signal"] += 1
            continue
        risks = ["低估值可能反映资产减值、负债或治理问题；关联交易与保守资产价值 UNKNOWN",
                 "公告事件/长期价格低迷未接通；不能认定市场过度反应",
                 "财报更正历史不可还原；本轮不作历史回测或收益有效性证明"]
        is_st = "ST" in q.name.upper()
        trap = is_st or (np is not None and np <= 0) or (not financial and cfo is not None and cfo <= 0) or (pe is not None and pe < 0) or (pb is not None and pb < 0)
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
        unknown = [label for label, n in (("本期归母净利润", np), ("同报告期经营现金流", cfo), ("对照期归母净利润", prior_np), ("PB", pb), ("PE(TTM)", pe)) if n is None]
        if unknown:
            risks.append("UNKNOWN：" + "、".join(unknown))
        candidates.append(dict(
            symbol=code, name=q.name, score=len(reasons) / 3, signals=reasons,
            price=number(value["CLOSE_PRICE"]), data_as_of=quote_day.isoformat(),
            quote_time=q.as_of, source=SOURCE + "；腾讯财经（同日价或随后交易日昨收交叉核对；成交另列行情时间）",
            pb=pb, pe_ttm=pe, total_cap=cap, turnover=turnover, amount=amount,
            industry=industry, parent_profit=np, operating_cashflow=cfo, prior_parent_profit=prior_np,
            financial_period=period.isoformat() if profit or cash else None,
            prior_period=prior_period.isoformat() if prior else None,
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
    """Apply evidence/risk gates before limiting; preserve full-screen denominators.

    The raw OR screen remains broad. Only comparable, financially supported rows
    reach this conservative manual-review shortlist. Counts partition raw matches;
    missing-field counts can overlap and are explicitly separate.
    """
    board = copy.deepcopy(board)
    rejected, missing, eligible = Counter(), Counter(), []
    for row in board["candidates"]:
        fields = {key: number(row.get(key)) for key in (
            "pb", "pe_ttm", "total_cap", "parent_profit", "prior_parent_profit",
            "operating_cashflow", "amount")}
        for key, value in fields.items():
            if value is None:
                missing[key] += 1
        industry = row.get("industry", "UNKNOWN")
        reason = None
        if row["quality"] == "价值陷阱风险" or "ST" in row["name"].upper():
            reason = "ST、亏损或现金流等明确风险"
        elif industry == "UNKNOWN" or any(x in industry for x in ("银行", "保险", "证券", "金融", "半导体", "软件", "生物", "医药", "医疗")):
            reason = "行业未知或优先比较模型不适用，需人工研究"
        elif any(v is None for v in fields.values()):
            reason = "优先比较所需财务或估值字段缺失"
        elif any(fields[k] <= 0 for k in ("pb", "pe_ttm", "total_cap", "parent_profit", "prior_parent_profit")):
            reason = "盈利、净资产或估值口径非正"
        elif number(fields["operating_cashflow"] / fields["parent_profit"]) is None:
            reason = "现金流与利润比率无效，口径需核实"
        elif fields["operating_cashflow"] / fields["parent_profit"] < .8:
            reason = "同报告期现金流对盈利支撑不足"
        elif fields["amount"] < MIN_AMOUNT_CNY:
            reason = "成交过低，退出风险较高"
        elif fields["pb"] > PB_CEILING and fields["pe_ttm"] > PE_CEILING:
            reason = "仅低关注线索，缺少本轮估值依据"
        if reason:
            rejected[reason] += 1
            continue
        cash_cover = fields["operating_cashflow"] / fields["parent_profit"]
        valuation_distance = max(fields["pb"] / PB_CEILING, fields["pe_ttm"] / PE_CEILING)
        row["priority_evidence"] = dict(cash_coverage=cash_cover, valuation_distance=valuation_distance)
        eligible.append(row)
    eligible.sort(key=lambda r: (
        -min(r["priority_evidence"]["cash_coverage"], 1),
        r["priority_evidence"]["valuation_distance"],
        r["pb"] / PB_CEILING + r["pe_ttm"] / PE_CEILING,
        -r["amount"], r["symbol"]))
    selected = eligible[:PRIORITY_LIMIT]
    for rank, row in enumerate(selected, 1):
        evidence = row["priority_evidence"]
        row["rank"] = rank
        row["priority_reason"] = (
            f"研究顺序{rank}/{len(eligible)}：两期归母为正、同报告期现金流/归母"
            f"{evidence['cash_coverage']:.2f}；PB {row['pb']:.2f}、PE {row['pe_ttm']:.2f}，"
            f"综合估值距离{evidence['valuation_distance']:.3f}；成交额达到本轮门槛。"
            "通过已接通字段的质量门，不表示净资产质量、负债或治理风险已经核实；"
            "卖压来源/原因未证实，不判断爆仓。")
    board["candidates"] = selected
    board["coverage"].update(priority_eligible=len(eligible), priority_rejected=sum(rejected.values()),
        priority_rejected_reasons=dict(rejected), priority_missing_fields=dict(missing),
        displayed=len(selected), deferred=max(0, len(eligible) - PRIORITY_LIMIT),
        priority_limit=PRIORITY_LIMIT, priority_method=PRIORITY_METHOD)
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
    cash = disclosures("RPT_DMSK_FN_CASHFLOW", "SECURITY_CODE,REPORT_DATE,NOTICE_DATE,NETCASH_OPERATE", period, "REPORT_DATE")
    return prioritize_board(screen_rows(valuations, quotes, securities, profits, prior, cash,
                       today=today, period=period, prior_period=prior_period, source_errors=source_errors))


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
