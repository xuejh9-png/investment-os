from __future__ import annotations

import pytest

from investment_os.storage.repository import Repository


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "test.db")

