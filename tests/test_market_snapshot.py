"""Retiring the quant UI must also stop ordinary desktop strategy execution."""
import json

from investment_os.research import snapshot


def test_market_refresh_skips_experiments_but_keeps_market_and_candidates(tmp_path, monkeypatch):
    calls = []
    dataset = {"id": "test-market", "symbols": ["test"], "rows": 2}
    monkeypatch.setattr(snapshot.dataset_mod, "build_dataset", lambda **kw: dataset)
    monkeypatch.setattr(snapshot.lab, "market_state", lambda store: {"status": "TEST_MARKET"})
    monkeypatch.setattr(snapshot.scanner, "compute_candidates", lambda **kw: {"status": "READY", "candidates": []})
    monkeypatch.setattr(snapshot.lab, "run_battery", lambda **kw: calls.append(kw) or [])
    path = tmp_path / "snapshot.json"
    monkeypatch.setattr(snapshot, "snapshot_path", lambda: path)

    result = snapshot.build_snapshot(store=object())
    assert calls == []
    assert result["status"] == "READY"
    assert result["market"] == {"status": "TEST_MARKET"}
    assert result["candidates"] == {"status": "READY", "candidates": []}
    assert result["experiments"] == result["comparison"] == []
    assert result["experiments_enabled"] is False
    assert "未运行策略实验" in result["bias_note"]
    assert json.loads(path.read_text())["experiments_enabled"] is False

    # Historical experiment tooling remains available only through deliberate opt-in.
    result = snapshot.build_snapshot(store=object(), include_experiments=True)
    assert len(calls) == 1 and calls[0]["persist"] is True
    assert result["experiments_enabled"] is True
