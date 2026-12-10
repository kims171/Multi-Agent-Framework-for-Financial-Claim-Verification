"""Smoke test: the Streamlit demo renders without exceptions on the cached data."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from src.config import REPORTS_DIR, ROOT  # noqa: E402


@pytest.mark.skipif(not (REPORTS_DIR / "multiagent").exists(), reason="no cached reports")
def test_app_renders_and_switches_company():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
    assert not at.exception
    at.selectbox[0].select(at.selectbox[0].options[1]).run()
    assert not at.exception
