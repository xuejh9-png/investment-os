from datetime import date

from investment_os.ai.service import AIResearchService, validate_ai_output
from investment_os.config import Settings
from investment_os.monitoring.rules import scan_risks
from investment_os.portfolio.calculator import calculate_portfolio


def test_stale_quote_is_explicit_and_alert_deduped(repo):
    account_id = repo.add_account("A", "brokerage", opening_cash=0, cash_verified=True)
    repo.add_snapshot(
        account_id=account_id, symbol="000538", name="云南白药", market="CN", quantity=100,
        market_value=5000, floating_pnl=0, observed_at="2026-01-01T00:00:00+08:00",
        source="test", verified=True,
    )
    portfolio = calculate_portfolio(repo, as_of=date(2026, 10, 9), stale_after_days=4)
    assert portfolio["positions"][0]["stale"] is True
    first = scan_risks(repo, portfolio)
    second = scan_risks(repo, portfolio)
    assert first["created"] >= 1
    assert second["created"] == 0
    assert any(row["alert_type"] == "stale_quote" for row in repo.list_alerts())


def test_no_event_causes_zero_ai_calls(repo, tmp_path):
    created, disclosure_id = repo.add_disclosure(
        symbol="000538", title="普通说明", published_at=None, fetched_at="2026-10-09",
        source="manual", source_url="https://example.com", importance="normal", content="一般事项",
    )
    disclosure = repo.list_disclosures()[0]
    settings = Settings(database_path=tmp_path / "x.db", ai_api_key="secret", ai_model="model")
    service = AIResearchService(repo, settings, request_fn=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not call")))
    result = service.process(disclosure)
    assert created and disclosure_id
    assert result == {"status": "skipped_no_event", "calls": 0}
    assert repo.list_ai_runs() == []


def test_missing_ai_citation_is_pending_verification():
    output = validate_ai_output({
        "event": "x", "thesis_impact": "y", "bull_evidence": [], "bear_evidence": [],
        "risks_uncertainties": [], "next_checks": [], "citations": [],
    })
    assert output["validation_status"] == "pending_verification"


def test_major_event_simulation_is_separate_from_real_facts(repo, tmp_path):
    repo.add_disclosure(
        symbol="000538", title="重大事项", published_at="2026-10-09", fetched_at="2026-10-09",
        source="manual", source_url="https://example.com/notice", importance="major",
    )
    disclosure = repo.list_disclosures()[0]
    service = AIResearchService(repo, Settings(database_path=tmp_path / "x.db"))
    result = service.process(disclosure, simulate=True)
    runs = repo.list_ai_runs()
    assert result["status"] == "simulated"
    assert result["calls"] == 0
    assert len(runs) == 2
    assert all(row["is_simulated"] == 1 for row in runs)

