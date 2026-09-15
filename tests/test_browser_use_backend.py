"""Tests for the optional browser_use backend and its playright-compatible surface."""

from __future__ import annotations

import asyncio
import http.server
import importlib.util
import json
import os
import socketserver
import threading
from contextlib import suppress
from typing import Any

import pytest

import edith.tools.browser_use_backend as backend_module
from edith.tools.browser_use_backend import BrowserUseTools
from edith.tools.workspace import ToolError


class FakeNode:
    def __init__(
        self,
        tag: str,
        attributes: dict[str, Any] | None = None,
        visible: bool = True,
        text: str = "",
        hash_: str = "hash",
        backend_node_id: int = 0,
    ) -> None:
        self.tag_name = tag
        self.attributes = attributes or {}
        self.is_visible = visible
        self._children_text = text
        self._hash = hash_
        self.backend_node_id = backend_node_id

    def get_all_children_text(self, max_depth: int = -1) -> str:
        return self._children_text

    def element_hash(self) -> str:
        return self._hash


class FakePage:
    def __init__(self, session: FakeSession) -> None:
        self.session = session

    async def evaluate(self, expression: str) -> str:
        return self.session.body_text

    async def get_element(self, backend_node_id: int) -> FakeElement:
        node = self.session.nodes.get(backend_node_id)
        return FakeElement(self.session, node)


class FakeElement:
    def __init__(self, session: FakeSession, node: FakeNode) -> None:
        self.session = session
        self.node = node

    async def click(self) -> None:
        href = (self.node.attributes or {}).get("href")
        base = self.session.url
        if href:
            from urllib.parse import urljoin

            self.session.url = urljoin(base, href)

    async def fill(self, text: str) -> None:
        self.session.filled = text


class FakeDomState:
    def __init__(self, nodes: dict[int, FakeNode]) -> None:
        object.__setattr__(self, "selector_map", nodes)


class FakeState:
    def __init__(self, url: str, title: str, nodes: dict[int, FakeNode]) -> None:
        self.url = url
        self.title = title
        self.dom_state = FakeDomState(nodes)


class FakeSession:
    def __init__(
        self, url: str = "https://example.test/", nodes: dict[int, FakeNode] | None = None
    ) -> None:
        self.url = url
        self.title = "fixture"
        self.nodes = nodes or {}
        self.body_text = "body text"
        self.filled = ""
        self.closed = False

    async def start(self) -> None:
        return None

    async def navigate_to(self, url: str) -> None:
        self.url = url

    async def get_browser_state_summary(self, include_screenshot: bool = True) -> FakeState:
        return FakeState(self.url, self.title, self.nodes)

    async def get_current_page_url(self) -> str:
        return self.url

    async def get_current_page(self) -> FakePage:
        return FakePage(self)

    async def get_element_by_index(self, index: int) -> FakeNode | None:
        return self.nodes.get(index)

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def tools() -> BrowserUseTools:
    return BrowserUseTools(lambda: False)


def _node(index: int, **kwargs: Any) -> tuple[int, FakeNode]:
    return index, FakeNode(backend_node_id=index, **kwargs)


async def test_build_targets_shapes() -> None:
    session = FakeSession(
        url="https://example.test/",
        nodes=dict(
            [
                _node(1, tag="a", attributes={"href": "/next"}, text="Next link"),
                _node(2, tag="button", text="Go"),
                _node(3, tag="input", attributes={"type": "email"}, text=""),
                _node(4, tag="textarea", text=""),
                _node(5, tag="select", text=""),
                _node(6, tag="span", text="noise"),
                _node(7, tag="input", attributes={"type": "password"}),
                _node(8, tag="input", attributes={"type": "hidden"}),
                _node(9, tag="a", attributes={"type": "nothing"}),
            ]
        ),
    )
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    result = json.loads(await tools.browser_read())
    assert result["url"] == session.url
    assert result["title"] == "fixture"
    assert result["text"] == session.body_text
    assert result["trust"]
    tags = [t["tag"] for t in result["targets"]]
    assert tags == ["a", "button", "input", "textarea", "select"]
    anchor = result["targets"][0]
    assert anchor["href"] == "https://example.test/next"
    assert "password" not in {t["type"] for t in result["targets"]}


async def test_redirect_to_loopback_rejected(tools: BrowserUseTools) -> None:
    session = FakeSession(url="http://127.0.0.1/private")
    tools.session = session
    tools.snapshot_url = "https://example.test/"
    with pytest.raises(ToolError, match="Local and private"):
        await tools.browser_read()


async def test_open_rejects_private_url_before_start() -> None:
    tools = BrowserUseTools(lambda: False)
    with pytest.raises(ToolError, match="Local and private"):
        await tools.browser_open("http://localhost/")
    assert tools.session is None


async def test_open_requires_public_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail_resolve(url: str) -> None:
        raise ToolError("Could not resolve a public website address")

    monkeypatch.setattr(backend_module, "resolve_public_url", fail_resolve)
    tools = BrowserUseTools(lambda: False)
    with pytest.raises(ToolError, match="Could not resolve"):
        await tools.browser_open("https://example.test/")
    assert tools.session is None


async def test_click_updates_url_and_targets() -> None:
    session = FakeSession(
        url="https://example.test/",
        nodes=dict([_node(1, tag="a", attributes={"href": "/landing"}, text="Go")]),
    )
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    first = json.loads(await tools.browser_read())
    target_id = first["targets"][0]["target_id"]
    second = json.loads(await tools.browser_click(target_id))
    assert session.url == "https://example.test/landing"
    assert second["url"] == session.url


async def test_click_blocks_private_href() -> None:
    session = FakeSession(
        url="https://example.test/",
        nodes=dict([_node(1, tag="a", attributes={"href": "http://127.0.0.1/secret"})]),
    )
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    first = json.loads(await tools.browser_read())
    target_id = first["targets"][0]["target_id"]
    original_url = session.url
    with pytest.raises(ToolError):
        await tools.browser_click(target_id)
    assert session.url == original_url


async def test_stale_page_rejected() -> None:
    session = FakeSession(url="https://other.test/")
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = "https://example.test/"
    record = {
        "index": 1,
        "hash": "h",
        "backend_node_id": 1,
        "details": {
            "tag": "button",
            "type": "",
            "text": "x",
            "href": "",
            "disabled": False,
            "editable": False,
        },
    }
    tools.targets = {"tid": record}
    with pytest.raises(ToolError, match="Page changed"):
        await tools.browser_click("tid")


async def test_changed_element_rejected() -> None:
    session = FakeSession(
        url="https://example.test/",
        nodes=dict([_node(1, tag="button", hash_="h")]),
    )
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    first = json.loads(await tools.browser_read())
    target_id = first["targets"][0]["target_id"]
    session.nodes = {1: FakeNode(tag="button", hash_="different", backend_node_id=1)}
    with pytest.raises(ToolError, match="Target changed"):
        await tools.browser_click(target_id)


async def test_disabled_element_rejected() -> None:
    session = FakeSession(
        url="https://example.test/",
        nodes=dict([_node(1, tag="button", attributes={"disabled": "", "type": ""})]),
    )
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    first = json.loads(await tools.browser_read())
    assert first["targets"][0]["disabled"] is True
    with pytest.raises(ToolError, match="disabled"):
        await tools.browser_click(first["targets"][0]["target_id"])


async def test_fill_rejects_password_and_non_editable() -> None:
    tools = BrowserUseTools(lambda: False)
    tools.session = FakeSession(
        url="https://example.test/",
        nodes=dict(
            [
                _node(1, tag="input", attributes={"type": "password"}, hash_="h"),
                _node(2, tag="div", hash_="h"),
            ]
        ),
    )
    tools.snapshot_url = "https://example.test/"
    tools.targets = {
        "pass": {
            "index": 1,
            "hash": "h",
            "backend_node_id": 1,
            "details": {
                "tag": "input",
                "type": "password",
                "text": "",
                "href": "",
                "disabled": False,
                "editable": False,
            },
        },
        "div": {
            "index": 2,
            "hash": "h",
            "backend_node_id": 2,
            "details": {
                "tag": "div",
                "type": "",
                "text": "",
                "href": "",
                "disabled": False,
                "editable": False,
            },
        },
    }
    with pytest.raises(ToolError, match="editable text field"):
        await tools.browser_fill("pass", "x")
    with pytest.raises(ToolError, match="editable text field"):
        await tools.browser_fill("div", "x")


async def test_fill_happy_path() -> None:
    session = FakeSession(
        url="https://example.test/",
        nodes=dict([_node(1, tag="input", attributes={"type": "text"}, text="")]),
    )
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    first = json.loads(await tools.browser_read())
    await tools.browser_fill(first["targets"][0]["target_id"], "hello")
    assert session.filled == "hello"


async def test_fill_rejects_overlong_text() -> None:
    tools = BrowserUseTools(lambda: False)
    with pytest.raises(ToolError, match="4,000"):
        await tools.browser_fill("tid", "x" * 4_001)


async def test_fill_rejects_non_string() -> None:
    tools = BrowserUseTools(lambda: False)
    with pytest.raises(ToolError, match="string"):
        await tools.browser_fill("tid", 42)


async def test_stop_requested_blocks_all() -> None:
    tools = BrowserUseTools(lambda: True)
    with pytest.raises(ToolError, match="stopped"):
        await tools.browser_read()
    with pytest.raises(ToolError, match="stopped"):
        await tools.browser_open("https://example.test/")


async def test_close_cleans_up(tools: BrowserUseTools) -> None:
    session = FakeSession(url="https://example.test/")
    tools.session = session
    await tools.browser_close()
    assert session.closed
    assert tools.session is None


async def test_cap_at_200_targets() -> None:
    nodes = {i: FakeNode(tag="button", backend_node_id=i) for i in range(250)}
    session = FakeSession(url="https://example.test/", nodes=nodes)
    tools = BrowserUseTools(lambda: False)
    tools.session = session
    tools.snapshot_url = session.url
    result = json.loads(await tools.browser_read())
    assert len(result["targets"]) == 200


def test_automation_uses_browser_use_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path

    from edith.tools.automation import AutomationTools
    from edith.tools.browser import BrowserTools

    workspace = Path(__file__).resolve().parents[1] / "tests"
    automation = AutomationTools(workspace, browser_provider="browser_use")
    assert isinstance(automation.browser, BrowserUseTools)
    default = AutomationTools(workspace)
    assert isinstance(default.browser, BrowserTools)


async def test_start_sets_hardening_env_before_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANONYMIZED_TELEMETRY", "true")
    captured: dict[str, str] = {}

    def raise_import(name: str) -> Any:
        captured["ANONYMIZED_TELEMETRY"] = os.environ.get("ANONYMIZED_TELEMETRY", "")
        raise ImportError("not installed")

    monkeypatch.setattr(backend_module.importlib, "import_module", raise_import)
    tools = BrowserUseTools(lambda: False)
    with pytest.raises(ToolError, match="optional automation-browser-use"):
        await tools._start()
    assert captured["ANONYMIZED_TELEMETRY"] == "False"


def test_hardening_env_forced_direct_assignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in backend_module._BROWSER_USE_HARDENING:
        monkeypatch.setenv(name, "true")
    backend_module._set_hardening_env()
    assert os.environ["ANONYMIZED_TELEMETRY"] == "False"
    assert os.environ["BROWSER_USE_DISABLE_EXTENSIONS"] == "1"
    assert os.environ["BROWSER_USE_CLOUD_SYNC"] == "False"


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1/secret",
        "http://127.0.0.1:22/",
        "http://[::1]/",
        "http://10.0.0.5/",
        "http://172.16.4.3/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://0.0.0.0/",
        "http://[fe80::1]/",
        "ws://127.0.0.1/socket",
        "ws://example.com/",
        "wss://example.com/",
    ],
)
def test_guard_allows_blocks_non_public_destinations(url: str) -> None:
    assert backend_module._guard_allows(url) is False


@pytest.mark.parametrize(
    "url",
    [
        "about:blank",
        "data:text/html,<h1>hi</h1>",
        "blob:https://example.com/uuid",
        "file:///C:/local.html",
        "chrome://newtab/",
    ],
)
def test_guard_allows_passes_thru_non_web_schemes(url: str) -> None:
    assert backend_module._guard_allows(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://1.1.1.1/",
        "https://93.184.216.34/",
        "http://www.example.invalid/",
        "http://127.1/",
    ],
)
def test_guard_allows_pends_on_dns_for_web_schemes(url: str) -> None:
    assert backend_module._guard_allows(url) is None


async def test_guard_destination_allows() -> None:
    assert await backend_module._guard_destination_allows("http://1.1.1.1/")
    assert await backend_module._guard_destination_allows("https://1.1.1.1/x")
    assert not await backend_module._guard_destination_allows("http://127.0.0.1/")
    assert not await backend_module._guard_destination_allows("http://127.1/")
    assert not await backend_module._guard_destination_allows("http://192.168.1.1/")
    assert not await backend_module._guard_destination_allows("http://2130706433/")
    assert not await backend_module._guard_destination_allows("ws://example.com/")


class _FakeFetchClient:
    class _Fetch:
        def __init__(self, owner: _FakeFetchClient) -> None:
            self.owner = owner

        async def enable(self, params: Any, session_id: str | None = None) -> None:
            self.owner.enable_calls += 1
            self.owner.last_enable_params = params

        async def failRequest(self, params: Any, session_id: str | None = None) -> None:
            self.owner.failed.append((params, session_id))

        async def continueRequest(self, params: Any, session_id: str | None = None) -> None:
            self.owner.continued.append((params, session_id))

    class _Register:
        class _Fetch:
            def __init__(self, owner: _FakeFetchClient) -> None:
                self.owner = owner

            def requestPaused(self, handler: Any) -> None:
                self.owner.request_paused_handler = handler

        def __init__(self, owner: _FakeFetchClient) -> None:
            self.Fetch = self._Fetch(owner)

    class _Send:
        def __init__(self, owner: _FakeFetchClient) -> None:
            self.Fetch = _FakeFetchClient._Fetch(owner)

    def __init__(self) -> None:
        self.failed: list[tuple[Any, str | None]] = []
        self.continued: list[tuple[Any, str | None]] = []
        self.enable_calls = 0
        self.last_enable_params: Any = None
        self.request_paused_handler: Any = None
        self.send = self._Send(self)
        self.register = self._Register(self)


async def test_request_guard_handler_blocks_private_and_websockets() -> None:
    client = _FakeFetchClient()
    handler = backend_module._request_guard_handler(client)
    handler({"requestId": "a", "request": {"url": "http://127.0.0.1/x"}}, "s1")
    handler({"requestId": "b", "request": {"url": "ws://example.com/"}}, "s1")
    handler({"requestId": "c", "request": {"url": "about:blank"}}, "s1")
    await asyncio.sleep(0)
    assert [entry[0]["requestId"] for entry in client.failed] == ["a", "b"]
    assert all(entry[0]["errorReason"] == "BlockedByClient" for entry in client.failed)
    assert all(entry[1] == "s1" for entry in client.failed)
    assert [entry[0]["requestId"] for entry in client.continued] == ["c"]


class _FakeSession:
    def __init__(self) -> None:
        self.cdp_client = _FakeFetchClient()

    async def get_or_create_cdp_session(self, target_id: str, focus: bool = False) -> Any:
        raise AssertionError("no target session configured")


async def _wait_until(predicate: Any, timeout: float = 3.0) -> bool:
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.1)
    return False


async def test_guard_keeper_rearms_after_client_reconnect() -> None:
    session = _FakeSession()
    stop_event = asyncio.Event()
    task = asyncio.create_task(backend_module._guard_keeper(session, stop_event))
    try:
        first = session.cdp_client
        assert await _wait_until(lambda: first.enable_calls >= 1)
        assert first.request_paused_handler is not None
        second = _FakeFetchClient()
        session.cdp_client = second
        assert await _wait_until(lambda: second.enable_calls >= 1)
        assert second.request_paused_handler is not None
        assert second.last_enable_params == {"patterns": [{"urlPattern": "*"}]}
    finally:
        stop_event.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


# ---- Optional real Edge integration test (EDITH_TEST_BROWSER_USE=1) ----


class _PageHandler(http.server.BaseHTTPRequestHandler):
    forbidden_base = ""

    def do_GET(self) -> None:
        if self.path == "/go":
            self.send_response(302)
            self.send_header("Location", self.forbidden_base + "/secret")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/clicked":
            self.wfile.write(
                b"<html><head><title>live</title></head><body>"
                b"<h1>CLICKED</h1><input id='in'></body></html>"
            )
        else:
            self.wfile.write(
                (
                    "<html><head><title>live</title></head><body>"
                    "<a id='go' href='/go'>go</a><button>btn</button>"
                    "<input id='in'>"
                    "<img src='" + self.forbidden_base + "/badge.png'>"
                    "<script>fetch('" + self.forbidden_base + "/data').catch(()=>{});</script>"
                    "<script>new WebSocket('ws://127.0.0.1:"
                    + self.forbidden_port
                    + "/socket');</script>"
                    "</body></html>"
                ).encode()
            )

    def log_message(self, *args: Any) -> None:
        pass


class _RecordingHandler(http.server.BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_GET(self) -> None:
        self.hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"blocked")

    def handle(self) -> None:
        with suppress(Exception):
            super().handle()

    def log_message(self, *args: Any) -> None:
        pass


_HAVE_BROWSER_USE = importlib.util.find_spec("browser_use") is not None
_REAL_LIVE_SKIP = not _HAVE_BROWSER_USE or os.getenv("EDITH_TEST_BROWSER_USE") != "1"


@pytest.mark.skipif(
    _REAL_LIVE_SKIP,
    reason="requires browser-use installed and EDITH_TEST_BROWSER_USE=1",
)
async def test_live_enforcement_never_reaches_forbidden_destinations() -> None:
    """Non-bypassing enforcement: the harness page host stands in for a public
    site (narrow, documented allowlist), while the forbidden private server runs
    under the exact same production policy checks and must receive zero hits.
    """
    forbidden = socketserver.TCPServer(("127.0.0.1", 0), _RecordingHandler)
    forbidden_port = forbidden.server_address[1]
    _RecordingHandler.hits = []
    forbidden_base = f"http://127.0.0.1:{forbidden_port}"

    class PageHandler(_PageHandler):
        pass

    PageHandler.forbidden_base = forbidden_base  # type: ignore[misc]
    PageHandler.forbidden_port = str(forbidden_port)  # type: ignore[misc]

    page_server = socketserver.TCPServer(("127.0.0.1", 0), PageHandler)
    page_port = page_server.server_address[1]
    page_base = f"http://127.0.0.1:{page_port}"

    threads = [
        threading.Thread(target=s.serve_forever, daemon=True) for s in (forbidden, page_server)
    ]
    for t in threads:
        t.start()

    original_public = backend_module.public_web_url
    original_resolve = backend_module.resolve_public_url

    def allow_page_host(url: str) -> str:
        if url.startswith(page_base):
            return url
        return original_public(url)

    async def resolve_page_host(url: str) -> None:
        if url.startswith(page_base):
            return
        await original_resolve(url)

    tools = BrowserUseTools(lambda: False, prohibited_domains=[".local", ".internal", "localhost"])
    backend_module.public_web_url = allow_page_host
    backend_module.resolve_public_url = resolve_page_host
    try:
        first = json.loads(await tools.browser_open(page_base + "/"))
        assert first["url"].startswith(page_base)
        anchor = next((t for t in first["targets"] if t["tag"] == "a"), None)
        assert anchor is not None
        await asyncio.sleep(2.0)
        assert _RecordingHandler.hits == [], "forbidden subresources reached the server"
        with pytest.raises(ToolError):
            await tools.browser_click(anchor["target_id"])
        await asyncio.sleep(2.0)
        assert not any(path == "/secret" for path in _RecordingHandler.hits), (
            "redirect reached the forbidden server"
        )
        second = json.loads(await tools.browser_open(page_base + "/"))
        field = next((t for t in second["targets"] if t["tag"] == "input"), None)
        assert field is not None
        await tools.browser_fill(field["target_id"], "hello")
        await asyncio.sleep(1.0)
        assert not any(
            path in {"/badge.png", "/data", "/socket"} for path in _RecordingHandler.hits
        )
    finally:
        backend_module.public_web_url = original_public
        backend_module.resolve_public_url = original_resolve
        await tools.aclose()
        page_server.shutdown()
        forbidden.shutdown()
