"""Playwright: load the page on the fixture repository, check every section renders with no console
errors and no script from the data runs, and save a screenshot of each section at 1280x720."""
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

SHOTS = Path(__file__).resolve().parents[1] / "screenshots"
SECTIONS = ["summary", "timeline", "ticket", "questions", "monitor", "checker", "code", "lessons", "context-tab", "about"]


def test_every_section_renders(server):
    base, app, _ = server
    SHOTS.mkdir(exist_ok=True)
    errors = []
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{base}/?t={app.token}")
        page.wait_for_selector("#summary .figure")
        page.wait_for_selector("#code details")
        assert "?t=" not in page.url  # the token is dropped from the address bar
        page.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
        for sid in SECTIONS:
            body = page.locator(f"#{sid} .body")
            assert body.inner_text().strip(), sid
            if sid in ("code", "monitor"):
                for d in page.locator(f"#{sid} details").all()[:3]:
                    d.evaluate("d => { d.open = true; d.dispatchEvent(new Event('toggle')); }")
                page.wait_for_timeout(300)
            page.locator(f"#{sid}").scroll_into_view_if_needed()
            page.evaluate(f"window.scrollTo(0, document.getElementById('{sid}').offsetTop - 60)")
            page.screenshot(path=str(SHOTS / f"{sid}.png"))
        assert page.evaluate("window.__xss === undefined")
        assert "<script>window.__xss=1</script>" in page.inner_text("#monitor")
        assert page.locator("main script, main img").count() == 0
        browser.close()
    assert errors == []
