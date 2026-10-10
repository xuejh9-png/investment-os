from __future__ import annotations

from investment_os.storage.repository import Repository


SEED_AS_OF = "2026-10-09T00:00:00+08:00"


def seed_database(repo: Repository) -> dict[str, int]:
    account = repo.get_account_by_name("证券账户（截图）")
    if not account:
        repo.add_account(
            "证券账户（截图）", "brokerage", "CNY", 359.70, SEED_AS_OF, True,
            "截至截图日的历史快照；准确交易时间待用户确认。",
        )
        account = repo.get_account_by_name("证券账户（截图）")
    assert account is not None
    snapshots = [
        ("159567", "港股创新药ETF银华", "ETF", 44_400, 30_147.60, -1_776.47),
        ("159516", "半导体设备ETF国泰", "ETF", 7_900, 4_913.80, -550.10),
        ("000538", "云南白药", "CN", 100, 5_140.00, 7.00),
    ]
    for symbol, name, market, quantity, value, pnl in snapshots:
        repo.add_snapshot(
            account_id=account["id"], symbol=symbol, name=name, market=market,
            quantity=quantity, market_value=value, floating_pnl=pnl, currency="CNY",
            observed_at=SEED_AS_OF, source="broker_screenshot_user_supplied", verified=True,
            notes="平均成本由截图市值减浮动盈亏推导，仅用于快照展示，不代表完整交易流水。",
        )
        repo.add_watchlist(symbol, name, "CN", asset_type="etf" if market == "ETF" else "stock", priority="high")
    # Five starter research candidates are watchlist entries only, never holdings.
    candidates = [
        ("600519", "贵州茅台", "消费"),
        ("300750", "宁德时代", "新能源"),
        ("600276", "恒瑞医药", "创新药"),
        ("002594", "比亚迪", "汽车"),
        ("688981", "中芯国际", "半导体"),
    ]
    for symbol, name, theme in candidates:
        repo.add_watchlist(symbol, name, "CN", asset_type="stock", theme=theme)
    return {"accounts": len(repo.list_accounts()), "snapshots": len(repo.latest_snapshots()), "watchlist": len(repo.list_watchlist())}

