"""Opt-in real Edge test against synthetic in-memory pages, never a personal profile."""

from __future__ import annotations

import json
import os
from typing import Any

import pytest

from edith.tools.browser import BrowserTools, public_web_url
from edith.tools.workspace import ToolError

pytestmark = pytest.mark.skipif(
    os.environ.get("EDITH_TEST_EDGE") != "1",
    reason="Set EDITH_TEST_EDGE=1 for the optional installed-Edge integration test",
)

HTML = """<!doctype html><html><head><title>EDITH browser test</title></head><body>
<h1>Test document</h1><input aria-label="Message"><input type="password" aria-label="Secret">
<input type="file" aria-label="Upload"><button onclick="location.href='/next'">Advance</button>
</body></html>"""


async def test_real_edge_observation_fill_click_and_cleanup(monkeypatch: Any) -> None:
    async def no_dns(url: str) -> None:
        # Synthetic pages are fulfilled in memory; private URLs still fail validation.
        public_web_url(url)

    monkeypatch.setattr("edith.tools.browser.resolve_public_url", no_dns)
    browser = BrowserTools(lambda: False, headless=True)
    real_browser: Any = None
    try:
        await browser._start()
        real_browser = browser.browser

        async def synthetic(route: Any) -> None:
            body = HTML if route.request.url.endswith("/") else "<h1>Next document</h1>"
            await route.fulfill(status=200, content_type="text/html", body=body)

        await browser.context.route("https://edith-browser.test/**", synthetic)
        initial = json.loads(await browser.browser_open("https://edith-browser.test/"))
        assert initial["title"] == "EDITH browser test"
        assert "Test document" in initial["text"]
        assert all(target["type"] not in {"password", "file"} for target in initial["targets"])
        field = next(target for target in initial["targets"] if target["text"] == "Message")
        filled = json.loads(await browser.browser_fill(field["target_id"], "Hello EDITH"))
        assert await browser.page.get_by_label("Message").input_value() == "Hello EDITH"
        with pytest.raises(ToolError, match="stale"):
            await browser.browser_fill(field["target_id"], "stale")
        empty_field = next(target for target in filled["targets"] if target["text"] == "Message")
        blank = json.loads(await browser.browser_fill(empty_field["target_id"], ""))
        assert await browser.page.get_by_label("Message").input_value() == ""

        # A page-script request to loopback goes through the production route guard.
        async with browser.page.expect_event("requestfailed") as denied:
            await browser.page.evaluate(
                "fetch('http://127.0.0.1:8765/health').catch(() => null)"
            )
        request = await denied.value
        assert request.failure.startswith("net::ERR_BLOCKED_BY_CLIENT")
        with pytest.raises(ToolError, match="private"):
            await browser.browser_open("http://127.0.0.1:8765")

        button = next(target for target in blank["targets"] if target["text"] == "Advance")
        next_page = json.loads(await browser.browser_click(button["target_id"]))
        assert next_page["url"].endswith("/next")
        assert "Next document" in next_page["text"]
        with pytest.raises(ToolError, match="stale"):
            await browser.browser_click(button["target_id"])
    finally:
        await browser.aclose()
    assert real_browser is not None and not real_browser.is_connected()
    assert browser.driver is None and browser.page is None and not browser.targets
