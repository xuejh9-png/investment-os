"""三类研究方向（A 折价 / C 合理估值成长 / B 周期下行待确认）的边界。

这些用例只用合成公司，不联网、不读真实账本。目的是锁住三件事：
1) 每个方向都能单独入选，不是只认低 PB；
2) 单期同比不能被当成「增长已验证」；
3) 优先名单在三类之间轮流取，不会被 A 类占满。
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date

from investment_os.research import scanner
from investment_os.research.feed import Quote

TODAY = date(2026, 11, 8)
PERIOD = date(2026, 9, 30)
PRIOR = date(2025, 12, 31)
YOY = date(2025, 9, 30)


def base_inputs(*, pb=.7, pe=10.0, cap=20e9, name="测试企业", industry="一般制造",
                profit=100.0, last_year_annual=100.0, last_year_same=100.0, cash=100.0,
                amount=1e8, turnover=2.0):
    v = dict(SECURITY_CODE="600100", SECUCODE="600100.SH", TRADE_DATE="2026-11-06",
             PB_MRQ=pb, PE_TTM=pe, TOTAL_MARKET_CAP=cap, CLOSE_PRICE=10, BOARD_NAME=industry)
    q = Quote("sh600100", name, 10, 10, 10, 10, 10, 1000, amount, turnover, 20e9, 20e9, "20261106150000")
    s = dict(symbol="sh.600100", name=name, ipo_date="2000-01-01", out_date=None, is_delisted=0,
             fetched_at="2026-11-08")
    p = dict(SECURITY_CODE="600100", REPORTDATE=str(PERIOD), NOTICE_DATE="2026-10-30",
             PARENT_NETPROFIT=profit)
    old = dict(SECURITY_CODE="600100", REPORTDATE=str(PRIOR), NOTICE_DATE="2026-04-20",
               PARENT_NETPROFIT=last_year_annual)
    same = dict(SECURITY_CODE="600100", REPORTDATE=str(YOY), NOTICE_DATE="2025-10-30",
                PARENT_NETPROFIT=last_year_same)
    c = dict(SECURITY_CODE="600100", REPORT_DATE=str(PERIOD), NOTICE_DATE="2026-10-30",
             NETCASH_OPERATE=cash)
    return v, q, s, p, old, same, c


def run(**kwargs):
    v, q, s, p, old, same, c = base_inputs(**kwargs)
    board = scanner.screen_rows(
        [v], {q.symbol: q}, [s], {"600100": [p]}, {"600100": [old]}, {"600100": [c]},
        today=TODAY, period=PERIOD, prior_period=PRIOR,
        yoy_profits={"600100": [same]}, yoy_period=YOY,
    )
    return board, (v, q, s, p, old, same, c)


def only_row(**kwargs):
    board, _ = run(**kwargs)
    assert len(board["candidates"]) == 1, board["candidates"]
    return board["candidates"][0]


def test_class_a_is_cheap_and_still_earning():
    row = only_row(pb=.7, pe=10, last_year_same=100)
    assert row["candidate_class"] == "A"
    assert row["status"] == "WATCH_EARLY"


def test_class_c_is_growth_at_a_reasonable_price():
    # PE 20（成长区间）、归母同比 +30%、现金流覆盖 1.0
    row = only_row(pb=2.5, pe=20, last_year_same=100 / 1.3)
    assert row["candidate_class"] == "C"
    assert row["status"] == "WATCH_EARLY"
    assert row["earnings_growth"] > .29
    # 单期同比不能证明增长可持续，必须写在风险里
    assert "增长质量未核实" in row["risk"]


def test_class_c_needs_both_growth_and_cash_support():
    # 增长够但现金流只有 0.5 → 不构成 C
    board, _ = run(pb=2.5, pe=20, last_year_same=100 / 1.3, cash=50)
    assert board["candidates"] == []
    # 现金流够但同比只有 +5% → 也不构成 C
    board, _ = run(pb=2.5, pe=20, last_year_same=100 / 1.05)
    assert board["candidates"] == []


def test_class_b_is_marked_pending_confirmation_not_buy():
    row = only_row(pb=1.2, pe=40, last_year_same=100 / .7, cash=150)
    assert row["candidate_class"] == "B"
    assert row["status"] == "NEEDS_CONFIRMATION"
    assert "周期见底" in row["risk"]


def test_loss_makers_and_stay_in_the_trap_bucket_even_if_cheap():
    row = only_row(pb=.5, pe=6, profit=-10)
    assert row["candidate_class"] == "X"
    assert row["status"] == "VALUE_TRAP_RISK"
    board, _ = run(pb=.5, pe=6, name="ST测试")
    assert board["candidates"][0]["quality"] == "价值陷阱风险"


def test_financials_and_specialists_are_not_forced_into_pe_pb():
    # 银行能用现金流以外的事实看一眼，但归为 M（模型不适用），不参与自动排序。
    assert only_row(industry="银行")["candidate_class"] == "M"
    # 半导体不给「便宜」的结论，连线索都不生成——这是既有规则，不因本轮改动放宽。
    board, _ = run(industry="半导体")
    assert board["candidates"] == []


def _priority_board(rows):
    """Build a board by hand so the selection rule can be tested without a network scan."""
    return {
        "status": "READY", "available": True, "as_of": "2026-11-06", "rule_version": scanner.RULE_VERSION,
        "candidates": rows,
        "coverage": {"eligible": len(rows), "tradable": len(rows), "source_records": len(rows)},
    }


def _row(symbol, klass, *, pb=1.0, pe=10.0, growth=.3, cash=1.0, amount=1e8, cap=20e9, profit=100.0):
    return {
        "symbol": symbol, "name": symbol, "candidate_class": klass, "quality": "待人工核验",
        "industry": "一般制造", "pb": pb, "pe_ttm": pe, "earnings_growth": growth,
        "cash_coverage": cash, "parent_profit": profit, "prior_parent_profit": profit,
        "operating_cashflow": profit * cash, "total_cap": cap, "amount": amount,
        "data_as_of": "2026-11-06", "rule_version": scanner.RULE_VERSION,
    }


def test_shortlist_interleaves_classes_instead_of_taking_ten_deep_value_names():
    rows = [_row(f"60{i:04d}", "A", pb=.5 + i / 100) for i in range(12)]
    rows += [_row(f"00{i:04d}", "C", pb=2.5, pe=18 + i, growth=.4) for i in range(5)]
    rows += [_row(f"30{i:04d}", "B", pb=1.2, pe=40, growth=-.3) for i in range(5)]
    result = scanner.prioritize_board(_priority_board(rows))
    picked = result["candidates"]
    assert len(picked) == 10
    classes = [r["candidate_class"] for r in picked]
    assert classes.count("A") >= 3 and classes.count("C") >= 1 and classes.count("B") >= 1
    # 轮流取：第 1、2、3 位分别是三类的第一名
    assert classes[:3] == ["A", "C", "B"]
    assert result["coverage"]["class_displayed"] == {"A": classes.count("A"), "C": classes.count("C"), "B": classes.count("B")}


def test_a_class_with_nothing_left_does_not_block_the_others():
    rows = [_row(f"60{i:04d}", "A", pb=.5) for i in range(3)]
    rows += [_row(f"00{i:04d}", "C", pb=2.5, pe=20, growth=.4) for i in range(8)]
    result = scanner.prioritize_board(_priority_board(rows))
    assert len(result["candidates"]) == 10
    assert sum(1 for r in result["candidates"] if r["candidate_class"] == "A") == 3


def test_class_c_with_broken_cash_coverage_is_refused_not_padded():
    rows = [_row("000001", "C", pb=2.5, pe=20, cash=.5)]
    result = scanner.prioritize_board(_priority_board(rows))
    assert result["candidates"] == []
    assert "现金流对盈利支撑不足" in "".join(result["coverage"]["priority_rejected_reasons"])


def test_base_effect_growth_is_not_sold_as_growth():
    # 同比 +500% 多半是低基数或卖资产：可见，但不进优先名单，也不叫「成长」。
    row = only_row(pb=2.5, pe=18, last_year_same=100 / 6.0)
    assert row["candidate_class"] == "G"
    assert row["status"] == "NEEDS_CONFIRMATION"
    result = scanner.prioritize_board(_priority_board([_row("000002", "G", pe=18, growth=5.0)]))
    assert result["candidates"] == []
    assert "增速异常" in "".join(result["coverage"]["priority_rejected_reasons"])


def test_base_effect_growth_is_not_sold_as_growth():
    # 同比 +500% 多半是低基数或卖资产：可见，但不进优先名单，也不叫「成长」。
    row = only_row(pb=2.5, pe=18, last_year_same=100 / 6.0)
    assert row["candidate_class"] == "G"
    assert row["status"] == "NEEDS_CONFIRMATION"
    result = scanner.prioritize_board(_priority_board([_row("000002", "G", pe=18, growth=5.0)]))
    assert result["candidates"] == []
    assert "增速异常" in "".join(result["coverage"]["priority_rejected_reasons"])
