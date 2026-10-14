from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any

from investment_os.storage.repository import Repository


@dataclass
class Position:
    account: str
    account_id: int
    symbol: str
    name: str
    market: str
    currency: str
    quantity: float
    average_cost: float | None
    cost_basis: float | None
    mark_price: float | None
    market_value: float | None
    unrealized_pnl: float | None
    realized_pnl: float
    valuation_date: str | None
    price_source: str | None
    stale: bool
    basis: str


def _is_stale(data_date: str | None, as_of: date, stale_after_days: int) -> bool:
    if not data_date:
        return True
    return (as_of - date.fromisoformat(data_date[:10])).days > stale_after_days


def _cash_effect(tx: dict[str, Any]) -> float:
    tx_type = tx["type"]
    amount = float(tx["amount"] or 0)
    fee = float(tx["fee"] or 0)
    tax = float(tx["tax"] or 0)
    gross = float(tx["quantity"] or 0) * float(tx["price"] or 0)
    if tx_type == "BUY":
        return -(gross + fee + tax)
    if tx_type == "SELL":
        return gross - fee - tax
    if tx_type == "FEE":
        return -(amount + fee + tax)
    if tx_type in {"DIVIDEND", "DEPOSIT", "TRANSFER_IN"}:
        return amount - fee - tax
    if tx_type in {"WITHDRAWAL", "TRANSFER_OUT"}:
        return -(amount + fee + tax)
    return 0.0


def calculate_portfolio(
    repo: Repository,
    *,
    as_of: date | None = None,
    stale_after_days: int = 4,
    quotes_override: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Calculate positions from latest verified baseline snapshots plus later transactions.

    Average-cost accounting is used. A snapshot cost is marked as derived whenever it came
    from snapshot market value minus snapshot floating P&L; it is not represented as a trade.

    ``quotes_override`` lets a caller (the desktop read-only API) supply an already
    quality-filtered symbol->quote mapping instead of the unfiltered
    ``Repository.latest_quotes()``. When omitted, behaviour is unchanged.
    """
    as_of = as_of or date.today()
    accounts = {int(row["id"]): row for row in repo.list_accounts()}
    snapshots = repo.latest_snapshots()
    if quotes_override is not None:
        quotes: dict[str, dict[str, Any]] = dict(quotes_override)
    else:
        quotes = {}
        for row in repo.latest_quotes():
            current = quotes.get(row["symbol"])
            if current is None or row["fetched_at"] > current["fetched_at"]:
                quotes[row["symbol"]] = row

    state: dict[tuple[int, str], dict[str, Any]] = {}
    snapshot_dates: dict[tuple[int, str], str] = {}
    cash = {account_id: float(a["opening_cash"] or 0) for account_id, a in accounts.items()}
    cash_known = {account_id: a["opening_cash"] is not None for account_id, a in accounts.items()}
    for snap in snapshots:
        key = (int(snap["account_id"]), snap["symbol"])
        average_cost = float(snap["average_cost"]) if snap["average_cost"] is not None else None
        state[key] = {
            "quantity": float(snap["quantity"]),
            "cost_basis": average_cost * float(snap["quantity"]) if average_cost is not None else None,
            "realized_pnl": 0.0,
            "name": snap["name"],
            "market": snap["market"],
            "currency": snap["currency"],
            "snapshot_market_value": snap["market_value"],
            "snapshot_pnl": snap["floating_pnl"],
            "snapshot_date": snap["observed_at"],
        }
        snapshot_dates[key] = snap["observed_at"]

    for tx in repo.list_transactions():
        tx_date = tx["occurred_at"][:10]
        if tx_date > as_of.isoformat():
            continue
        account_id = int(tx["account_id"])
        opening_as_of = accounts[account_id].get("opening_as_of")
        # An opening balance is already a point-in-time baseline. Older imported
        # transactions remain auditable but must not be counted into cash twice.
        if not (cash_known.get(account_id) and opening_as_of and tx["occurred_at"] <= opening_as_of):
            cash[account_id] = cash.get(account_id, 0.0) + _cash_effect(tx)
        if not tx.get("symbol") or tx["type"] not in {"BUY", "SELL", "DIVIDEND"}:
            continue
        key = (account_id, tx["symbol"])
        # The position snapshot is the opening balance: only apply trades after it.
        if snapshot_dates.get(key) and tx["occurred_at"] <= snapshot_dates[key]:
            continue
        item = state.setdefault(
            key,
            {
                "quantity": 0.0, "cost_basis": 0.0, "realized_pnl": 0.0,
                "name": tx.get("name") or tx["symbol"], "market": tx.get("market") or "CN",
                "currency": tx.get("currency") or "CNY", "snapshot_market_value": None,
                "snapshot_pnl": None, "snapshot_date": None,
            },
        )
        if tx["type"] == "BUY":
            qty = float(tx["quantity"])
            added_cost = qty * float(tx["price"]) + float(tx["fee"] or 0) + float(tx["tax"] or 0)
            item["quantity"] += qty
            item["cost_basis"] = None if item["cost_basis"] is None else item["cost_basis"] + added_cost
        elif tx["type"] == "SELL":
            qty = float(tx["quantity"])
            if qty > item["quantity"] + 1e-9:
                raise ValueError(f"{tx['symbol']} 卖出数量超过可用持仓")
            if item["cost_basis"] is None or item["quantity"] <= 0:
                item["cost_basis"] = None
            else:
                average_cost = item["cost_basis"] / item["quantity"]
                removed_cost = average_cost * qty
                proceeds = qty * float(tx["price"]) - float(tx["fee"] or 0) - float(tx["tax"] or 0)
                item["realized_pnl"] += proceeds - removed_cost
                item["cost_basis"] -= removed_cost
            item["quantity"] -= qty
        elif tx["type"] == "DIVIDEND":
            item["realized_pnl"] += float(tx["amount"] or 0) - float(tx["tax"] or 0)

    positions: list[Position] = []
    for (account_id, symbol), item in state.items():
        if abs(item["quantity"]) < 1e-9:
            continue
        quote = quotes.get(symbol)
        if quote:
            mark_price = float(quote["close"])
            valuation_date = quote["data_date"]
            market_value = mark_price * item["quantity"]
            price_source = quote["source"]
            stale = _is_stale(valuation_date, as_of, stale_after_days)
            basis = "latest_quote"
        elif item["snapshot_market_value"] is not None:
            market_value = float(item["snapshot_market_value"])
            mark_price = market_value / item["quantity"] if item["quantity"] else None
            valuation_date = item["snapshot_date"][:10]
            price_source = "historical_snapshot"
            stale = True
            basis = "historical_snapshot"
        else:
            mark_price = market_value = None
            valuation_date = price_source = None
            stale = True
            basis = "unavailable"
        cost_basis = item["cost_basis"]
        average_cost = cost_basis / item["quantity"] if cost_basis is not None and item["quantity"] else None
        unrealized = market_value - cost_basis if market_value is not None and cost_basis is not None else None
        positions.append(
            Position(
                account=accounts[account_id]["name"], account_id=account_id, symbol=symbol,
                name=item["name"], market=item["market"], currency=item["currency"],
                quantity=item["quantity"], average_cost=average_cost, cost_basis=cost_basis,
                mark_price=mark_price, market_value=market_value, unrealized_pnl=unrealized,
                realized_pnl=item["realized_pnl"], valuation_date=valuation_date,
                price_source=price_source, stale=stale, basis=basis,
            )
        )

    confirmed_security_value = sum(p.market_value for p in positions if p.market_value is not None)
    confirmed_cash = sum(cash[account_id] for account_id in cash if cash_known.get(account_id))
    return {
        "positions": [asdict(p) for p in positions],
        "cash_by_account": [
            {
                "account": accounts[account_id]["name"], "cash": value,
                "currency": accounts[account_id]["currency"], "verified": cash_known.get(account_id, False),
            }
            for account_id, value in cash.items()
        ],
        "confirmed_security_value": confirmed_security_value,
        "confirmed_cash": confirmed_cash,
        "confirmed_total_assets": confirmed_security_value + confirmed_cash,
        "has_unknown_assets": True,
        "performance_available": len(repo.query("SELECT id FROM nav_history LIMIT 2")) >= 2,
    }
