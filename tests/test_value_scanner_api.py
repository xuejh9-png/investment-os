"""The new read-only route must authenticate before requesting any scan."""
import pytest
pytest.importorskip('fastapi')
pytest.importorskip('httpx')
from fastapi.testclient import TestClient
from investment_os.api.desktop import create_app
from investment_os.research import scanner
from investment_os import __version__


def test_health_reports_product_version_without_creating_a_ledger(tmp_path):
    db = tmp_path / 'nonexistent.db'
    client = TestClient(create_app(db, 'test-token'))
    assert client.get('/health').status_code == 401
    response = client.get('/health', headers={'x-investment-os-token': 'test-token'})
    assert response.status_code == 200
    assert response.json()['version'] == __version__
    assert response.json()['db_readable'] is False
    assert not db.exists()


def test_auth_origin_and_get_only(tmp_path, monkeypatch):
    calls = []
    class Service:
        def get(self, **kwargs):
            calls.append(kwargs)
            return {'status':'READY','available':True,'candidates':[]}
    monkeypatch.setattr(scanner, 'SERVICE', Service())
    client = TestClient(create_app(tmp_path/'nonexistent.db', 'test-token'))
    path = '/api/research/opportunities'
    assert client.get(path).status_code == 401
    assert client.get(path, headers={'x-investment-os-token':'test-token','origin':'https://evil.example'}).status_code == 403
    assert not calls
    response = client.get(path+'?refresh=true', headers={'x-investment-os-token':'test-token'})
    assert response.status_code == 200 and calls == [{'refresh':True}]
    assert client.post(path, headers={'x-investment-os-token':'test-token'}).status_code == 405
    assert not (tmp_path/'nonexistent.db').exists()
