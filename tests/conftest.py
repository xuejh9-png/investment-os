from __future__ import annotations

import pytest

from investment_os.storage.repository import Repository


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "test.db")


@pytest.fixture(autouse=True)
def _isolate_research_dir(tmp_path_factory, monkeypatch):
    """No test may write into the user's real ``$APP_DATA_DIR/research/``.

    The radar appends run records and snapshots there. A test that forgets to redirect the
    directory would leave fake "failed" runs in the app the user is actually looking at,
    which is worse than a slow test. Tests that set the variable themselves still win.
    """
    monkeypatch.setenv("INVESTMENT_OS_RESEARCH_DIR", str(tmp_path_factory.mktemp("research")))

