import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_server import settings

from edith.agent import Agent
from edith.auth import load_or_create_token
from edith.memory import MemoryStore
from edith.server import create_app
from edith.shared_chat import SharedChat
from edith.tools import WorkspaceTools


@pytest.mark.asyncio
async def test_shared_waiters_wake_and_conflicting_requests_are_rejected() -> None:
    chat = SharedChat()
    waits = [asyncio.create_task(chat.snapshot(0, 10)) for _ in range(2)]
    await asyncio.sleep(0)
    chat.begin("Inspect this project")
    snapshots = await asyncio.wait_for(asyncio.gather(*waits), 1)
    assert snapshots[0] == snapshots[1]
    assert snapshots[0]["busy"] is True
    with pytest.raises(ValueError, match="running request"):
        chat.begin("Conflicting request")
    with pytest.raises(ValueError, match="Finish or cancel"):
        chat.reset()
    chat.failed()
    assert not (await chat.snapshot())["busy"]
    for _ in range(100):
        chat.append("user", "bounded history")
    assert len((await chat.snapshot())["messages"]) == 80


def test_cross_display_approval_resume_reset_and_auth(tmp_path: Path, monkeypatch) -> None:
    class Model:
        outputs = iter(
            [
                {
                    "type": "tool",
                    "name": "create_file",
                    "arguments": {"path": "test_shared.py", "content": "assert 2 + 3 == 5\n"},
                },
                {
                    "type": "tool",
                    "name": "run_command",
                    "arguments": {"program": "python", "args": ["test_shared.py"], "cwd": "."},
                },
                {
                    "type": "tool",
                    "name": "verify_changes",
                    "arguments": {"paths": ["test_shared.py"]},
                },
                {"type": "final", "content": "Created and verified test_shared.py."},
            ]
        )

        async def complete(self, messages):
            return json.dumps(next(self.outputs))

    agent = Agent(Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    monkeypatch.setattr("edith.server.build_agent", lambda *_: agent)
    app = create_app(settings(tmp_path))
    token = load_or_create_token(tmp_path / "data")
    with TestClient(app) as desktop, TestClient(app) as phone:
        url = "/v1/display/conversation"
        params = {"workspace": str(tmp_path), "wait": 0}
        assert phone.get(url, params=params).status_code == 401
        for client in (desktop, phone):
            client.cookies.set("edith_session", token)
        initial = desktop.get(url, params=params).json()
        assert (
            phone.get(url, params={"workspace": str(tmp_path.parent), "wait": 0}).status_code == 403
        )
        created = desktop.post(
            "/v1/tasks",
            json={
                "message": "Create and verify the test file",
                "workspace": str(tmp_path),
                "shared_display": True,
                "retain_memory": False,
                "conversation_id": initial["conversation_id"],
                "requires_confirmation": ["create_file"],
            },
        ).json()
        assert created["status"] == "waiting_approval"
        snapshot_response = phone.get(url, params=params)
        assert snapshot_response.headers["cache-control"] == "no-store"
        snapshot = snapshot_response.json()
        assert snapshot["result"]["pending_approval"] == created["pending_approval"]
        assert "tool_trace" not in snapshot["result"]
        assert desktop.post(url + "/new", params={"workspace": str(tmp_path)}).status_code == 409
        task = created["task_id"]
        approval = phone.post(
            f"/v1/tasks/{task}/approve", json={"call_id": created["pending_approval"]["call_id"]}
        ).json()
        assert phone.post(f"/v1/tasks/{task}/resume", json=approval).json()["status"] == "completed"
        final = desktop.get(url, params=params).json()
        assert final["result"]["status"] == "completed"
        assert len(final["messages"]) == 3
        assert final == phone.get(url, params=params).json()
        assert phone.post(f"/v1/tasks/{task}/resume", json=approval).status_code == 409
        cleared = phone.post(url + "/new", params={"workspace": str(tmp_path)}).json()
        assert cleared["conversation_id"] != initial["conversation_id"]
        assert desktop.get(url, params=params).json()["messages"] == []
        # A stale display cannot silently append its old request to the new chat.
        assert (
            desktop.post(
                "/v1/chat",
                json={
                    "message": "old tab message",
                    "workspace": str(tmp_path),
                    "shared_display": True,
                    "conversation_id": initial["conversation_id"],
                },
            ).status_code
            == 409
        )
        phone.post(f"/v1/tasks/{task}/cancel")
        assert desktop.get(url, params=params).json()["messages"] == []
