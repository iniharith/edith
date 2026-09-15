"""Opt-in real Edge check: two paired displays, scripted model, no model weights."""

import asyncio
import json
import socket
import tempfile
import time
from pathlib import Path

import uvicorn
from playwright.async_api import async_playwright

import edith.server as server_module
from edith.agent import Agent
from edith.config import Settings
from edith.memory import MemoryStore
from edith.pairing import issue_pairing
from edith.tools import WorkspaceTools


async def main() -> None:
    class Model:
        async def complete(self, messages):
            await asyncio.sleep(0.1)
            return '{"type":"final","content":"Shared reply from the scripted test."}'

    with tempfile.TemporaryDirectory(prefix="edith-shared-ui-") as temporary:
        root = Path(temporary)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        config = Settings(
            model="test-model",
            model_base_url="http://127.0.0.1:1/v1",
            model_api_key="local",
            host="127.0.0.1",
            port=listener.getsockname()[1],
            allowed_workspaces=(root,),
            data_dir=root / "data",
            max_agent_steps=2,
            command_timeout_seconds=5,
        )
        agent = Agent(Model(), WorkspaceTools(root), MemoryStore(root / "memory.db"))
        original = server_module.build_agent
        server_module.build_agent = lambda *_: agent
        server = uvicorn.Server(uvicorn.Config(server_module.create_app(config), log_level="error"))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            while not server.started:
                if task.done():
                    await task
                await asyncio.sleep(0.05)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(channel="msedge", headless=True)
                try:
                    pages = []
                    errors = []
                    for width, height in ((1280, 900), (430, 850)):
                        context = await browser.new_context(
                            viewport={"width": width, "height": height}
                        )
                        page = await context.new_page()
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        code = issue_pairing(config.data_dir)
                        await page.goto(f"http://127.0.0.1:{config.port}/#pair={code}")
                        await page.wait_for_function("sharedReady === true")
                        pages.append(page)
                    await pages[0].locator("#prompt").fill("Send this between displays")
                    started = time.perf_counter()
                    await pages[0].locator("#send").click()
                    for page in pages:
                        await (
                            page.locator("#transcript .assistant")
                            .filter(has_text="Shared reply from the scripted test.")
                            .wait_for()
                        )
                        assert await page.locator("#transcript .message").count() == 2
                    elapsed = round((time.perf_counter() - started) * 1000)
                    await pages[1].reload()
                    await pages[1].wait_for_function("sharedReady === true")
                    assert await pages[1].locator("#transcript .message").count() == 2
                    await pages[1].locator("#newChat").click()
                    for page in pages:
                        await page.wait_for_function(
                            "document.querySelectorAll('#transcript .message').length === 0"
                        )
                    assert not errors, errors
                    print(
                        json.dumps(
                            {
                                "passed": True,
                                "paired_displays": 2,
                                "send_to_both_ms": elapsed,
                                "reload_duplicates": 0,
                                "new_chat_synced": True,
                                "javascript_errors": errors,
                                "model": "scripted; not live-model performance",
                            }
                        )
                    )
                finally:
                    await browser.close()
        finally:
            server.should_exit = True
            await task
            listener.close()
            server_module.build_agent = original


if __name__ == "__main__":
    asyncio.run(main())
