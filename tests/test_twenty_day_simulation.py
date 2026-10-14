from datetime import date, timedelta

from investment_os.portfolio.calculator import calculate_portfolio


def test_twenty_trading_day_refresh_has_stable_position_and_no_duplicate_event(repo):
    repo.add_account("模拟账户", "brokerage", opening_cash=10_000, cash_verified=True)
    repo.add_transaction({
        "external_id": "only-buy", "occurred_at": "2026-09-01T10:00:00+08:00",
        "account": "模拟账户", "type": "BUY", "symbol": "600000", "name": "测试股",
        "market": "CN", "quantity": 100, "price": 10, "fee": 5, "tax": 0,
        "currency": "CNY", "source": "simulation",
    })
    start = date(2026, 9, 1)
    expected_uid = None
    for index in range(20):
        day = start + timedelta(days=index)
        repo.upsert_quote({
            "symbol": "600000", "market": "CN", "data_date": day.isoformat(),
            "close": 10 + index / 10, "previous_close": 10 + max(index - 1, 0) / 10,
            "currency": "CNY", "source": "20-day-fixture", "fetched_at": f"{day}T16:00:00Z",
        })
        created, event_id = repo.add_disclosure(
            symbol="600000", title="同一公告", published_at="2026-09-01T18:00:00+08:00",
            fetched_at=f"{day}T18:01:00Z", source="simulation",
            source_url="https://example.com/same.pdf", importance="normal",
        )
        expected_uid = event_id
        if index == 0:
            assert created is True
        else:
            assert created is False
    portfolio = calculate_portfolio(repo, as_of=start + timedelta(days=19))
    assert len(repo.list_transactions()) == 1
    assert len(repo.list_disclosures()) == 1
    assert repo.list_disclosures()[0]["id"] == expected_uid
    assert portfolio["positions"][0]["quantity"] == 100
    assert portfolio["positions"][0]["market_value"] == 1_190

