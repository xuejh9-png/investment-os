from pathlib import Path

from investment_os.portfolio.calculator import calculate_portfolio
from investment_os.seed import SEED_AS_OF, seed_database


def test_seed_snapshot_is_exact_and_does_not_invent_remaining_assets(repo):
    seed_database(repo)
    portfolio = calculate_portfolio(repo)
    by_symbol = {row["symbol"]: row for row in portfolio["positions"]}
    assert by_symbol["159567"]["quantity"] == 44_400
    assert by_symbol["159516"]["market_value"] == 4_913.80
    assert by_symbol["000538"]["market_value"] == 5_140.00
    assert all(row["valuation_date"] == SEED_AS_OF[:10] for row in portfolio["positions"])
    assert portfolio["confirmed_total_assets"] == 40_561.10
    assert len(repo.list_accounts()) == 1
    assert portfolio["has_unknown_assets"] is True


def test_sensitive_local_files_are_gitignored():
    text = Path(".gitignore").read_text(encoding="utf-8")
    assert ".env" in text
    assert "data/*.db" in text
    source = "\n".join(path.read_text(encoding="utf-8") for path in Path("investment_os").rglob("*.py"))
    assert "sk-" not in source

