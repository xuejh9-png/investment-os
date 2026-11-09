"""Adversarial value-screen cases; synthetic companies, isolated files, no network."""
from dataclasses import replace
from datetime import date
import hashlib
import json
import sqlite3
import threading

import pytest
from investment_os.research import scanner
from investment_os.research.feed import Quote

TODAY = date(2026, 11, 8)
PERIOD = date(2026, 9, 30)
PRIOR = date(2025, 12, 31)


def inputs():
    v = dict(SECURITY_CODE="600100", SECUCODE="600100.SH", TRADE_DATE="2026-11-06",
             PB_MRQ=.7, PE_TTM=10, TOTAL_MARKET_CAP=20e9, CLOSE_PRICE=10, BOARD_NAME="一般制造")
    q = Quote("sh600100", "测试企业", 10, 10, 10, 10, 10, 1000, 1e8, 2, 20e9, 20e9, "20261106150000")
    s = dict(symbol="sh.600100", name="测试企业", ipo_date="2000-01-01", out_date=None, is_delisted=0, fetched_at="2026-11-08")
    p = dict(SECURITY_CODE="600100", REPORTDATE=str(PERIOD), NOTICE_DATE="2026-10-30", PARENT_NETPROFIT=100)
    old = dict(SECURITY_CODE="600100", REPORTDATE=str(PRIOR), NOTICE_DATE="2026-04-20", PARENT_NETPROFIT=100)
    c = dict(SECURITY_CODE="600100", REPORT_DATE=str(PERIOD), NOTICE_DATE="2026-10-30", NETCASH_OPERATE=100)
    return v, q, s, p, old, c


def run(v, q, s, p, old, c):
    return scanner.screen_rows([v], {q.symbol: q}, [s], {"600100": [p]}, {"600100": [old]}, {"600100": [c]}, today=TODAY, period=PERIOD, prior_period=PRIOR)


def test_independent_asset_and_earnings_paths_not_all_conditions_required():
    v, q, s, p, old, c = inputs()
    b = run(v, q, s, p, old, c)
    assert len(b['candidates'][0]['signals']) == 2
    v['PB_MRQ'] = 2
    assert len(run(v, q, s, p, old, c)['candidates'][0]['signals']) == 1
    p['PARENT_NETPROFIT'] = -10
    assert not run(v, q, s, p, old, c)['candidates']
    v['PB_MRQ'] = .5
    row = run(v, q, s, p, old, c)['candidates'][0]
    assert row['quality'] == '价值陷阱风险' and '亏损' in row['risk']


@pytest.mark.parametrize('field,value', [('PB_MRQ', None), ('PB_MRQ', 0), ('PB_MRQ', float('nan'))])
def test_unknown_pb_not_zero_and_no_padding(field, value):
    v, q, s, p, old, c = inputs()
    v[field], v['PE_TTM'] = value, None
    assert run(v, q, s, p, old, c)['candidates'] == []


@pytest.mark.parametrize('mutation,reason', [
    ('delisted','退市或尚未上市'), ('suspended','停牌、无成交或可交易性未知'),
    ('future','估值快照过期或日期无效'), ('stale','估值快照过期或日期无效'),
    ('demo','演示或离线数据'), ('mismatch','两源参考价不一致'), ('missing','上市状态未核验'),
])
def test_exclusion_denominators(mutation, reason):
    v, q, s, p, old, c = inputs()
    if mutation == 'delisted': s['is_delisted'] = 1
    if mutation == 'suspended': q = replace(q, volume=0)
    if mutation == 'future': v['TRADE_DATE'] = '2026-11-09'
    if mutation == 'stale': v['TRADE_DATE'] = '2026-10-01'
    if mutation == 'demo': v['is_demo'] = True
    if mutation == 'mismatch': q = replace(q, price=11)
    if mutation == 'missing': s['ipo_date'] = None
    b = run(v, q, s, p, old, c)
    assert not b['candidates']
    assert b['coverage']['excluded_reasons'] == {reason: 1}
    assert b['coverage']['source_records'] == b['coverage']['excluded'] + b['coverage']['tradable']


@pytest.mark.parametrize('mutation', ['future_notice', 'same_day_notice', 'wrong_period', 'demo', 'cash_missing'])
def test_financial_quality_not_cross_period_or_future(mutation):
    v, q, s, p, old, c = inputs()
    v['PB_MRQ'] = None
    if mutation == 'future_notice': p['NOTICE_DATE'] = '2026-11-09'
    if mutation == 'same_day_notice': p['NOTICE_DATE'] = '2026-11-06'
    if mutation == 'wrong_period': c['REPORT_DATE'] = '2026-06-30'
    if mutation == 'demo': c['source'] = 'offline_demo'
    if mutation == 'cash_missing': c['NETCASH_OPERATE'] = None
    b = run(v, q, s, p, old, c)
    assert not b['candidates']
    assert b['coverage']['financial_covered'] == 0


def test_low_liquidity_not_rewarded_and_st_not_a_recovery_signal():
    v, q, s, p, old, c = inputs()
    v.update(PB_MRQ=2, PE_TTM=None, TOTAL_MARKET_CAP=4e9)
    q = replace(q, turnover_rate=.2, name='ST测试')
    assert len(run(v, q, s, p, old, c)['candidates']) == 1
    q = replace(q, amount_cny=1000)
    assert not run(v, q, s, p, old, c)['candidates']
    v['PB_MRQ'] = .5
    row = run(v, q, s, p, old, c)['candidates'][0]
    assert row['quality'] == '价值陷阱风险' and '退出困难' in row['risk']
    assert len(row['signals']) == 1


def test_specialist_models_and_etf_not_forced_into_pe_pb():
    v, q, s, p, old, c = inputs()
    v['BOARD_NAME'] = '半导体'
    assert not run(v, q, s, p, old, c)['candidates']
    v.update(TOTAL_MARKET_CAP=4e9)
    q = replace(q, turnover_rate=.2)
    row = run(v, q, s, p, old, c)['candidates'][0]
    assert '模型不适用' in row['risk'] and len(row['signals']) == 1
    v['SECUCODE'] = '512000.SH'
    assert not run(v, q, s, p, old, c)['candidates']


def test_read_securities_is_readonly(tmp_path):
    path = tmp_path/'pit.db'
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE pit_securities(symbol TEXT)')
        c.execute("INSERT INTO pit_securities VALUES ('sh.600100')")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    assert scanner.read_securities(path) == [{'symbol': 'sh.600100'}]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert list(tmp_path.iterdir()) == [path]


def test_pagination_rejects_partial_and_duplicates(monkeypatch):
    monkeypatch.setattr(scanner.feed, '_fetch', lambda *a, **k: json.dumps({'success': True, 'result': {'data': [{'SECURITY_CODE':'x'}], 'count':2, 'pages':1}}))
    with pytest.raises(RuntimeError, match='不完整'): scanner.market_rows('report','cols','condition')
    monkeypatch.setattr(scanner.feed, '_fetch', lambda *a, **k: json.dumps({'success': True, 'result': {'data': [{'SECURITY_CODE':'x'}]*2, 'count':2, 'pages':1}}))
    with pytest.raises(RuntimeError, match='重复'): scanner.market_rows('report','cols','condition')


def test_worker_deduplicates_concurrent_requests_and_does_not_leak_errors():
    entered, release = threading.Event(), threading.Event()
    calls = []
    def builder():
        calls.append(1); entered.set(); release.wait(3)
        raise ValueError('secret path must not leak')
    service = scanner.ScannerService(builder)
    assert service.get()['status'] == 'BUILDING'
    assert entered.wait(1)
    for _ in range(10): assert service.get(refresh=True)['status'] == 'BUILDING'
    release.set()
    for _ in range(100):
        if not service.running: break
        threading.Event().wait(.01)
    result = service.get()
    assert result['status'] == 'FAILED' and 'secret' not in str(result) and len(calls) == 1


def test_nonfinite_liquidity_is_excluded_and_optional_turnover_becomes_unknown():
    v, q, s, p, old, c = inputs()
    for field in ('amount_cny', 'volume'):
        b = run(v, replace(q, **{field: float('nan')}), s, p, old, c)
        assert not b['candidates'] and b['coverage']['tradable'] == 0
        json.dumps(b, allow_nan=False)
    b = run(v, replace(q, turnover_rate=float('nan')), s, p, old, c)
    assert b['candidates'][0]['turnover'] is None
    json.dumps(b, allow_nan=False)


def test_legacy_snapshot_uses_shared_nonblocking_service(monkeypatch):
    calls = []
    class Service:
        def get(self):
            calls.append(1)
            return {'status':'BUILDING','available':False,'candidates':[]}
    monkeypatch.setattr(scanner, 'SERVICE', Service())
    monkeypatch.setattr(scanner, 'build_value_board', lambda: pytest.fail('must not run another scanner'))
    assert scanner.compute_candidates(store=None,dataset={})['status'] == 'BUILDING'
    assert calls == [1]


def test_next_session_quote_checks_previous_close_without_mixing_valuation_price():
    v, q, s, p, old, c = inputs()
    # Test a current-session quote against a previous-session valuation snapshot.
    v['TRADE_DATE'] = '2026-11-05'
    q = replace(q, price=12, prev_close=10)
    row = run(v, q, s, p, old, c)['candidates'][0]
    assert row['price'] == 10 and row['data_as_of'] == '2026-11-05'
    assert row['quote_time'] == '20261106150000'


def test_a_share_disclosure_filter_and_empty_days_are_explicit(monkeypatch):
    seen = []
    def fake_fetch(url, **kwargs):
        seen.append(url)
        return json.dumps({'result':None,'code':9201,'success':False})
    monkeypatch.setattr(scanner.feed,'_fetch',fake_fetch)
    assert scanner.market_rows('x','y','z') == []


def test_bank_cashflow_is_not_judged_as_industrial_profit_quality():
    v, q, s, p, old, c = inputs()
    v['BOARD_NAME'] = '银行'
    c['NETCASH_OPERATE'] = -100
    row = run(v,q,s,p,old,c)['candidates'][0]
    assert row['quality'] != '价值陷阱风险'
    assert '金融业现金流不可套用' in row['risk']
    assert len(row['signals']) == 1


def test_negative_equity_is_warned_even_when_small_cap_signal_fires():
    v, q, s, p, old, c = inputs()
    v.update(PB_MRQ=-1,PE_TTM=None,TOTAL_MARKET_CAP=4e9)
    q = replace(q,turnover_rate=.2)
    row = run(v,q,s,p,old,c)['candidates'][0]
    assert row['quality'] == '价值陷阱风险' and '非正PB不适用' in row['risk']


def priority_board(count=1):
    board = run(*inputs())
    base = board['candidates'][0]
    board['candidates'] = [dict(base, symbol=f'{600100+i:06d}', pb=.5+i/100) for i in range(count)]
    board['coverage'].update(eligible=count, tradable=count, source_records=count)
    return board


@pytest.mark.parametrize('count', [0, 1, 10, 11, 30])
def test_priority_limits_after_quality_gate_and_preserves_denominators(count):
    board = priority_board(count)
    result = scanner.prioritize_board(board)
    coverage = result['coverage']
    assert len(result['candidates']) == min(count, 10)
    assert coverage['eligible'] == coverage['priority_eligible'] + coverage['priority_rejected']
    assert coverage['priority_eligible'] == coverage['displayed'] + coverage['deferred']
    assert coverage['eligible'] == count
    assert len(board['candidates']) == count  # no mutation of raw diagnostics
    assert all('priority_reason' in r and r['rank'] == i for i, r in enumerate(result['candidates'], 1))


@pytest.mark.parametrize('changes,reason', [
    ({'name': 'ST测试'}, '明确风险'),
    ({'quality': '价值陷阱风险'}, '明确风险'),
    ({'industry': '银行'}, '不适用'),
    ({'industry': '半导体'}, '不适用'),
    ({'industry': 'UNKNOWN'}, '行业未知'),
    ({'parent_profit': None}, '字段缺失'),
    ({'prior_parent_profit': None}, '字段缺失'),
    ({'operating_cashflow': float('nan')}, '字段缺失'),
    ({'pb': None}, '字段缺失'),
    ({'pe_ttm': -2}, '非正'),
    ({'prior_parent_profit': -2}, '非正'),
    ({'operating_cashflow': 79}, '支撑不足'),
    ({'parent_profit': 1e-300, 'operating_cashflow': 1e300}, '比率无效'),
    ({'amount': scanner.MIN_AMOUNT_CNY-1}, '成交过低'),
    ({'pb': 2, 'pe_ttm': 20}, '缺少本轮估值依据'),
])
def test_priority_refuses_weak_evidence_without_padding(changes, reason):
    board = priority_board()
    board['candidates'][0].update(changes)
    result = scanner.prioritize_board(board)
    assert result['candidates'] == []
    assert result['coverage']['priority_rejected'] == 1
    assert any(reason in r for r in result['coverage']['priority_rejected_reasons'])
    json.dumps(result, allow_nan=False)  # rejected nonfinite inputs cannot leak into UI


def test_priority_does_not_use_signal_count_or_extreme_cashflow_to_win():
    board = priority_board(12)
    rows = board['candidates']
    rows[0].update(pb=.01, pe_ttm=1000, signals=['a', 'b', 'c'])
    rows[1].update(pb=.8, pe_ttm=12, operating_cashflow=100)
    rows[2].update(pb=.9, pe_ttm=13, operating_cashflow=10000)
    rows[3].update(pb=.001, pe_ttm=1, parent_profit=None)
    result = scanner.prioritize_board(board)
    symbols = [r['symbol'] for r in result['candidates']]
    assert rows[3]['symbol'] not in symbols  # missing evidence never gets a place
    assert rows[0]['symbol'] not in symbols  # cheap PB/three signals cannot hide high PE
    assert symbols.index(rows[1]['symbol']) < symbols.index(rows[2]['symbol'])
    reversed_board = dict(board, candidates=list(reversed(rows)))
    assert [r['symbol'] for r in scanner.prioritize_board(reversed_board)['candidates']] == symbols


def test_priority_keeps_independent_valuation_paths_but_requires_cash_support():
    for pb, pe in ((.7, 20), (2, 10)):
        board = priority_board()
        board['candidates'][0].update(pb=pb, pe_ttm=pe)
        assert len(scanner.prioritize_board(board)['candidates']) == 1
    board['candidates'][0].update(parent_profit=None, operating_cashflow=None)
    coverage = scanner.prioritize_board(board)['coverage']
    assert coverage['priority_rejected'] == 1
    assert coverage['priority_missing_fields'] == {'parent_profit': 1, 'operating_cashflow': 1}


def test_build_value_board_applies_priority_after_public_scan(monkeypatch):
    v, q, s, p, old, c = inputs()
    monkeypatch.setattr(scanner, 'read_securities', lambda path: [s])
    monkeypatch.setattr(scanner.feed, 'batch_quotes', lambda *a, **k: {q.symbol: q})
    def source(report, columns, condition):
        if report == 'RPT_VALUEANALYSIS_DET': return [v]
        if report == 'RPT_DMSK_FN_CASHFLOW': return [c]
        return [old] if str(PRIOR) in condition else [p]
    monkeypatch.setattr(scanner, 'market_rows', source)
    result = scanner.build_value_board(today=TODAY)
    assert result['coverage']['priority_limit'] == 10
    assert result['candidates'][0]['priority_reason']
