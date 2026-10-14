import pytest

from investment_os.portfolio.performance import max_drawdown, time_weighted_return


def test_max_drawdown_known_series():
    assert max_drawdown([100, 120, 90, 99]) == -0.25


def test_missing_history_returns_none():
    assert max_drawdown([]) is None
    assert max_drawdown([100]) is None
    assert time_weighted_return([{"nav": 100, "external_flow": 0}]) is None


def test_twr_removes_external_cash_flow():
    points = [
        {"nav": 100, "external_flow": 0},
        {"nav": 160, "external_flow": 50},  # 10% investment return, plus 50 contribution
        {"nav": 176, "external_flow": 0},   # another 10%
    ]
    assert round(time_weighted_return(points), 6) == 0.21


def test_nav_csv_import_is_idempotent(repo):
    content = """account_scope,data_date,nav,external_flow,source
confirmed_portfolio,2026-01-01,100,0,test
confirmed_portfolio,2026-01-02,160,50,test
"""
    assert repo.import_nav_csv(content) == {"written": 2}
    assert repo.import_nav_csv(content) == {"written": 2}
    rows = repo.query("SELECT * FROM nav_history ORDER BY data_date")
    assert len(rows) == 2
    assert time_weighted_return(rows) == pytest.approx(0.1)
