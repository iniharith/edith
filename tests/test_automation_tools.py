from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from edith.tools.automation import AutomationTools
from edith.tools.browser import BrowserTools, public_web_url, resolve_public_url
from edith.tools.desktop import DesktopTools
from edith.tools.workspace import ToolError


@pytest.mark.parametrize("url", [
    "file:///C:/secret.txt", "javascript:alert(1)", "https://user:pass@example.com",
    "http://127.0.0.1", "http://[::1]", "http://169.254.169.254", "https://192.168.0.1",
    "http://localhost", "https://printer.local", "https://localhost./", "http://printer",
    "https://example.com:9222", "https://example.com\\@127.0.0.1", "https://example.com\n",
])
def test_browser_rejects_local_credential_and_nonweb_urls(url: str) -> None:
    with pytest.raises(ToolError):
        public_web_url(url)


def test_browser_accepts_normal_public_urls() -> None:
    assert public_web_url("https://docs.python.org/3/") == "https://docs.python.org/3/"


async def test_browser_rejects_hostname_resolving_to_private_ip(monkeypatch: Any) -> None:
    monkeypatch.setattr("socket.getaddrinfo", lambda *args: [(2, 1, 6, "", ("10.0.0.5", 80))])
    with pytest.raises(ToolError, match="private"):
        await resolve_public_url("https://example.com/")


def browser_target() -> tuple[BrowserTools, Any]:
    browser = BrowserTools(lambda: False)
    browser.page = Mock(url="https://example.com/", is_closed=Mock(return_value=False))
    browser.snapshot_url = "https://example.com/"
    details = {
        "tag": "input", "type": "text", "text": "Search", "href": "",
        "disabled": False, "editable": False,
    }
    element = Mock(
        is_visible=AsyncMock(return_value=True), evaluate=AsyncMock(return_value=details),
        click=AsyncMock(), fill=AsyncMock(),
    )
    browser.targets["observed"] = (element, details)
    return browser, element


async def test_browser_rejects_target_after_navigation() -> None:
    browser, element = browser_target()
    browser.page.url = "https://example.com/new"
    with pytest.raises(ToolError, match="Page changed"):
        await browser.browser_click("observed")
    element.click.assert_not_called()


async def test_browser_rejects_changed_element() -> None:
    browser, element = browser_target()
    element.evaluate.return_value = {"tag": "input", "type": "password"}
    with pytest.raises(ToolError, match="Target changed"):
        await browser.browser_fill("observed", "hello")
    element.fill.assert_not_called()


async def test_browser_rejects_unobserved_target() -> None:
    browser, element = browser_target()
    with pytest.raises(ToolError, match="stale"):
        await browser.browser_click("model-invented-selector")
    element.click.assert_not_called()


async def test_browser_fill_uses_observed_handle_once() -> None:
    browser, element = browser_target()
    browser.browser_read = AsyncMock(return_value="new snapshot")  # type: ignore[method-assign]
    assert await browser.browser_fill("observed", "hello") == "new snapshot"
    element.fill.assert_awaited_once_with("hello", timeout=10_000)
    assert not browser.targets


def desktop_target(tmp_path: Path, app: str = "notepad.exe") -> tuple[DesktopTools, Any, str]:
    desktop = DesktopTools(tmp_path, lambda: False)
    backend = Mock(
        windows=Mock(return_value=[{
            "handle": 10, "pid": 20, "created": 30, "application": app, "title": "Draft",
        }]),
        foreground=Mock(return_value=True), matches=Mock(return_value=True),
        modifiers_pressed=Mock(return_value=False), owns_point=Mock(return_value=True),
        bounds=Mock(return_value=(100, 200, 300, 400)),
    )
    desktop.backend = backend
    window_id = json.loads(desktop.desktop_windows())["windows"][0]["window_id"]
    return desktop, backend, window_id


def test_desktop_rejects_shell_launch(tmp_path: Path) -> None:
    desktop, backend, _ = desktop_target(tmp_path)
    with pytest.raises(ToolError, match="Supported apps"):
        desktop.desktop_launch("powershell -Command anything")
    backend.launch.assert_not_called()


def test_desktop_rejects_shell_window_input(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path, "powershell.exe")
    with pytest.raises(ToolError, match="only"):
        desktop.desktop_type(window_id, "whoami")
    backend.type_text.assert_not_called()


def test_desktop_rejects_stale_window_id(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)
    desktop.desktop_windows()
    with pytest.raises(ToolError, match="changed window"):
        desktop.desktop_type(window_id, "hello")
    backend.type_text.assert_not_called()


def test_desktop_rejects_recycled_process(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)
    backend.matches.return_value = False
    with pytest.raises(ToolError, match="changed window"):
        desktop.desktop_key(window_id, "enter")
    backend.key.assert_not_called()


def test_desktop_stops_when_foreground_changes(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)

    def fake_type(text: str, guard: Any) -> None:
        guard()
        backend.foreground.return_value = False
        guard()

    backend.type_text.side_effect = fake_type
    with pytest.raises(ToolError, match="lost focus"):
        desktop.desktop_type(window_id, "hello")


@pytest.mark.parametrize("coords", [(200, 10), (-1, 10), (True, 10), (10, 500)])
def test_desktop_rejects_outside_or_invalid_coordinates(tmp_path: Path, coords: Any) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)
    with pytest.raises(ToolError, match="Coordinates"):
        desktop.desktop_click(window_id, *coords)
    backend.click.assert_not_called()


def test_desktop_checks_overlay_before_click(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)
    backend.owns_point.return_value = False
    backend.click.side_effect = lambda x, y, guard: guard()
    with pytest.raises(ToolError, match="covered"):
        desktop.desktop_click(window_id, 10, 10)


def test_desktop_rejects_held_modifier_keys(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)
    backend.modifiers_pressed.return_value = True
    with pytest.raises(ToolError, match="modifier"):
        desktop.desktop_type(window_id, "hello")
    backend.type_text.assert_not_called()


def test_desktop_rejects_control_character_input(tmp_path: Path) -> None:
    desktop, backend, window_id = desktop_target(tmp_path)
    with pytest.raises(ToolError, match="control"):
        desktop.desktop_type(window_id, "hello\n")
    with pytest.raises(ToolError, match="Unsupported key"):
        desktop.desktop_key(window_id, "win+r")
    backend.type_text.assert_not_called()
    backend.key.assert_not_called()


async def test_automation_stop_prevents_os_calls_but_allows_cleanup(tmp_path: Path) -> None:
    tools = AutomationTools(tmp_path, lambda: True)
    tools.desktop.backend = Mock()
    with pytest.raises(ToolError, match="stopped"):
        await tools.execute("desktop_windows", {})
    tools.desktop.backend.windows.assert_not_called()
    assert "Closed" in await tools.execute("browser_close", {})


async def test_automation_rejects_extra_and_missing_arguments(tmp_path: Path) -> None:
    tools = AutomationTools(tmp_path)
    with pytest.raises(ToolError, match="Arguments"):
        await tools.execute("desktop_launch", {"app": "notepad", "args": ["x"]})
    with pytest.raises(ToolError, match="Arguments"):
        await tools.execute("browser_open", {})
    with pytest.raises(ToolError, match="JSON int"):
        await tools.execute("desktop_click", {"window_id": "a", "x": True, "y": 0})


async def test_automation_cancel_stops_pending_work_and_closes_browser(tmp_path: Path) -> None:
    tools = AutomationTools(tmp_path)
    started = asyncio.Event()

    async def pending() -> str:
        started.set()
        await asyncio.Future()
        return ""

    tools.browser.browser_read = pending  # type: ignore[method-assign]
    tools.browser.aclose = AsyncMock()  # type: ignore[method-assign]
    operation = asyncio.create_task(tools.execute("browser_read", {}))
    await started.wait()
    operation.cancel()
    with pytest.raises(asyncio.CancelledError):
        await operation
    assert tools._stopped()
    tools.browser.aclose.assert_awaited_once()
