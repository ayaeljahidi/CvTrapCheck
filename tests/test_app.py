"""Smoke test of the Streamlit interface."""
from streamlit.testing.v1 import AppTest

from tests.conftest import ROOT


def test_demo_flow_and_every_page(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "")

    def script(page):
        app = AppTest.from_string(
            f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n"
            f"from ui import common, pages\ncommon.init_state()\npages.{page}()\n",
            default_timeout=60,
        )
        return app

    scanner = script("scanner").run()
    next(b for b in scanner.button if "demo set" in b.label).click().run()
    assert not scanner.exception and len(scanner.session_state.results) == 7
    for page in ["dashboard", "security", "evaluation", "comparison", "reports", "about"]:
        app = script(page)
        for key in ("results", "files", "analyzed_total", "job"):
            app.session_state[key] = scanner.session_state[key]
        app.run()
        assert not app.exception, page
    assert not AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run().exception
