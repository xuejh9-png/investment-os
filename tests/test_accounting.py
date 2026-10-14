from __future__ import annotations

from datetime import date

import pytest

from investment_os.portfolio.calculator import calculate_portfolio


def add_tx(repo, external_id, account, tx_type, **kwargs):
    payload = {
        "external_id": external_id,
        "occurred_at": kwargs.pop("occurred_at", "2026-10-10T10:00:00+08:00"),
        "account": account,
        "type": tx_type,
        "symbol": kwargs.pop("symbol", None),
        "name": kwargs.pop("name", None),
        "market": "CN",
        "quantity": kwargs.pop("quantity", None),
        "price": kwargs.pop("price", None),
        "amount": kwargs.pop("amount", None),
        "fee": kwargs.pop("fee", 0),
        "tax": kwargs.pop("tax", 0),
        "currency": "CNY",
        "transfer_ref": kwargs.pop("transfer_ref", None),
        "source": "test",
    }
    return repo.add_transaction(payload)


def test_buy_sell_fee_dividend_deposit_and_transfer(repo):
    repo.add_account("A", "brokerage", opening_cash=10_000, opening_as_of="2026-10-09", cash_verified=True)
    repo.add_account("B", "bank", opening_cash=2_000, opening_as_of="2026-10-09", cash_verified=True)
    add_tx(repo, "dep", "A", "DEPOSIT", amount=1_000)
    add_tx(repo, "buy", "A", "BUY", symbol="600000", name="测试股", quantity=100, price=10, fee=5)
    add_tx(repo, "sell", "A", "SELL", symbol="600000", name="测试股", quantity=40, price=12, fee=2, tax=1)
    add_tx(repo, "div", "A", "DIVIDEND", symbol="600000", name="测试股", amount=20, tax=2)
    add_tx(repo, "out", "A", "TRANSFER_OUT", amount=500, transfer_ref="xfer-1")
    add_tx(repo, "in", "B", "TRANSFER_IN", amount=500, transfer_ref="xfer-1")
    repo.upsert_quote({
        "symbol": "600000", "market": "CN", "data_date": "2026-10-10", "close": 11,
        "previous_close": 10.5, "currency": "CNY", "source": "test", "fetched_at": "2026-10-10T16:00:00Z",
    })
    result = calculate_portfolio(repo, as_of=date(2026, 10, 10))
    position = result["positions"][0]
    assert position["quantity"] == 60
    assert position["cost_basis"] == pytest.approx(603)
    assert position["realized_pnl"] == pytest.approx(93)
    assert position["unrealized_pnl"] == pytest.approx(57)
    # Transfers cancel at total-portfolio scope; external deposit changes capital, not realized P&L.
    assert result["confirmed_cash"] == pytest.approx(12_490)
    assert position["realized_pnl"] != 1_000


def test_sell_more_than_position_rejected_during_calculation(repo):
    repo.add_account("A", "brokerage", opening_cash=0, cash_verified=True)
    add_tx(repo, "bad-sell", "A", "SELL", symbol="600000", quantity=1, price=10)
    with pytest.raises(ValueError, match="超过可用持仓"):
        calculate_portfolio(repo, as_of=date(2026, 10, 10))

