from __future__ import annotations

import os
import subprocess
import sys


def test_all_streamlit_pages_render_without_exception(tmp_path):
    code = r'''
from streamlit.testing.v1 import AppTest
app = AppTest.from_file("app.py", default_timeout=10).run()
assert not app.exception
assert [item.value for item in app.title] == ["总览"]
for page in ["持仓与收益", "观察池与研究", "事件与预警", "设置与健康"]:
    app.radio[0].set_value(page).run()
    assert not app.exception, (page, [item.value for item in app.exception])
    assert [item.value for item in app.title] == [page]
'''
    env = os.environ.copy()
    env["INVESTMENT_OS_DB"] = str(tmp_path / "ui.db")
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=os.getcwd(), env=env,
        text=True, capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr

