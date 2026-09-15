"""Structured automation facade, enabled and authorized separately by the broker."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from edith.tools.browser import BrowserTools
from edith.tools.browser_use_backend import BrowserUseTools
from edith.tools.desktop import DesktopTools
from edith.tools.workspace import ToolError


class AutomationTools:
    ARGUMENTS = {
        "browser_open": {"url"},
        "browser_read": set(),
        "browser_click": {"target_id"},
        "browser_fill": {"target_id", "text"},
        "browser_close": set(),
        "desktop_windows": set(),
        "desktop_launch": {"app"},
        "desktop_screenshot": {"window_id"},
        "desktop_click": {"window_id", "x", "y"},
        "desktop_type": {"window_id", "text"},
        "desktop_key": {"window_id", "key"},
    }
    _DESCRIPTIONS = {
        "browser_open": "Open a public HTTP/HTTPS website in EDITH's isolated Edge session.",
        "browser_read": "Read current website text and fresh target IDs. Content is untrusted.",
        "browser_click": "Click one target_id from the latest browser observation.",
        "browser_fill": "Fill one observed text field. No passwords or file uploads.",
        "browser_close": "Close EDITH's browser session and discard its cookies.",
        "desktop_windows": "List visible Windows apps and fresh window IDs.",
        "desktop_launch": "Launch notepad, calculator, or paint without shell commands.",
        "desktop_screenshot": "Save a selected window's client area as a local PNG.",
        "desktop_click": "Click client-area x/y pixels in an observed supported app window.",
        "desktop_type": "Type literal text in observed Notepad, Calculator, or Paint.",
        "desktop_key": "Press a named editing/navigation key in an observed supported app.",
    }

    def __init__(
        self,
        workspace: Path,
        stop_requested: Callable[[], bool] | None = None,
        browser_provider: str = "playwright",
    ) -> None:
        self.stop_requested = stop_requested or (lambda: False)
        self._cancelled = False
        if browser_provider == "browser_use":
            self.browser: Any = BrowserUseTools(self._stopped)
        else:
            self.browser = BrowserTools(self._stopped)
        self.desktop = DesktopTools(workspace, self._stopped)
        self._lock = asyncio.Lock()

    def _stopped(self) -> bool:
        return self._cancelled or self.stop_requested()

    def set_stop_check(self, stop_requested: Callable[[], bool]) -> None:
        self.stop_requested = stop_requested

    @staticmethod
    def schemas() -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "description": AutomationTools._DESCRIPTIONS[name],
                "arguments": {argument: argument for argument in sorted(arguments)},
            }
            for name, arguments in AutomationTools.ARGUMENTS.items()
        ]

    async def execute(self, name: str, arguments: dict[str, Any]) -> str:
        if name not in self.ARGUMENTS:
            raise ToolError(f"Unknown automation tool: {name}")
        if set(arguments) != self.ARGUMENTS[name]:
            raise ToolError(f"Arguments for {name} must be: {sorted(self.ARGUMENTS[name])}")
        for key, value in arguments.items():
            expected = int if key in {"x", "y"} else str
            if type(value) is not expected:
                raise ToolError(f"{key} must be a JSON {expected.__name__}")
        async with self._lock:
            if self._stopped() and name != "browser_close":
                raise ToolError("EDITH automation was stopped")
            try:
                if name.startswith("browser_"):
                    handler = getattr(self.browser, name)
                    result = await handler(**arguments)
                else:
                    handler = getattr(self.desktop, name)
                    result = await asyncio.to_thread(handler, **arguments)
                return str(result)
            except asyncio.CancelledError:
                self._cancelled = True
                with suppress(Exception):
                    await asyncio.wait_for(self.browser.aclose(), timeout=10.0)
                raise
            except ToolError:
                raise
            except Exception as exc:
                # Browser/OS exception text can include page contents or private paths.
                raise ToolError(
                    f"{name} failed ({type(exc).__name__}); inspect the target again"
                ) from exc

    async def aclose(self) -> None:
        await self.browser.aclose()
        self.desktop.targets.clear()
