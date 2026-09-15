"""Real local HUD smoke check, including an actual model greeting request."""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from edith.pairing import issue_pairing


async def main() -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="msedge", headless=True)
        page = await browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        code = issue_pairing(Path("data"))
        await page.context.request.post(
            "http://127.0.0.1:8765/v1/display/pair", data={"code": code}
        )
        await page.goto("http://127.0.0.1:8765/")
        await page.wait_for_function("!document.getElementById('send').disabled")
        await page.locator("#hudView").click()
        assert await page.locator("#transcript").is_visible()
        assert await page.locator(".welcome").is_visible()
        await page.locator("#settings").click()
        await page.locator("#pairQr").click()
        await page.locator("#pairImage").wait_for(state="visible")
        await page.locator('#connection button[aria-label="Close"]').click()
        await page.locator("#prompt").fill("Hello EDITH. Reply with a short greeting.")
        async with page.expect_response(
            lambda response: response.url.endswith("/v1/chat"), timeout=240000
        ) as pending:
            await page.locator("#send").click()
            print("HUD send accepted; waiting for local inference", flush=True)
        response = await pending.value
        print("Chat HTTP status:", response.status, flush=True)
        print(await response.text(), flush=True)
        assert response.ok
        assert not errors, errors
        await browser.close()


asyncio.run(main())
