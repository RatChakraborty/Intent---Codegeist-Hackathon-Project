"""Loads the page on the fixture repository, checks every section renders with no console errors and
that hostile text shows as text, and saves screenshots to dashboard/screenshots/fixture-*.png."""
import os
import shutil
import threading
from pathlib import Path

import pytest

import serve

pw = pytest.importorskip("playwright.sync_api")
CHROME = os.environ.get("DASHBOARD_CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
SECTIONS = ["summary", "timeline", "ticket", "questions", "monitor", "checker", "code", "lessons", "context-tab", "about"]
OUT = Path(__file__).resolve().parents[1] / "screenshots"


def test_page_renders(repo):
    srv, st = serve.make_server(repo, port=18900)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    errors, dialogs = [], []
    try:
        with pw.sync_playwright() as p:
            try:
                browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else p.chromium.launch()
            except Exception as e:
                pytest.skip(f"no browser: {e}")
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
            page.goto(f"http://127.0.0.1:{st.port}/?t={st.token}")
            page.wait_for_selector(".figure", timeout=20000)
            page.wait_for_selector("#code-body details", timeout=20000)
            assert "t=" not in page.url  # token removed from the address bar
            OUT.mkdir(exist_ok=True)
            for s in SECTIONS:
                el = page.locator("#" + s)
                assert el.inner_text().strip(), s
                el.screenshot(path=str(OUT / f"fixture-{s}.png"))
            body = page.inner_text("body")
            assert "<script>alert('x')</script>" in body  # hostile text is shown as text
            assert page.locator("main script").count() == 0
            assert "Blocked code is in the final diff" in body and "Fixed" in body and "Not retried" in body
            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()
    assert not dialogs
    assert not errors, errors
