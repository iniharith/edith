from pathlib import Path

from fastapi.testclient import TestClient
from test_learning import TestProtector, recovery

from edith.agent import Agent
from edith.auth import load_or_create_token
from edith.config import Settings
from edith.learning import LessonStore
from edith.memory import MemoryStore
from edith.server import create_app
from edith.tools import WorkspaceTools


def configuration(root: Path) -> Settings:
    return Settings(
        model="test",
        model_base_url="http://127.0.0.1:1",
        model_api_key="local",
        host="127.0.0.1",
        port=8765,
        allowed_workspaces=(root,),
        data_dir=root / "data",
        max_agent_steps=3,
        command_timeout_seconds=5,
    )


def test_lesson_review_and_deletion_require_authentication_and_workspace_scope(
    tmp_path, monkeypatch
):
    monkeypatch.setattr("edith.server.WindowsDataProtector", TestProtector)
    settings = configuration(tmp_path)
    store = LessonStore(settings.data_dir / "lessons.db", TestProtector())
    lesson_id = store.record(tmp_path, "source-task", "postage", recovery(), verified=True)
    token = load_or_create_token(settings.data_dir)
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(create_app(settings)) as client:
        assert client.get("/v1/lessons", params={"workspace": str(tmp_path)}).status_code == 401
        reviewed = client.get("/v1/lessons", params={"workspace": str(tmp_path)}, headers=headers)
        assert reviewed.status_code == 200
        assert reviewed.json()["lessons"][0]["id"] == lesson_id
        assert reviewed.json()["lessons"][0]["training_eligible"] is False
        outside = tmp_path / "other"
        outside.mkdir()
        assert (
            client.delete(
                f"/v1/lessons/{lesson_id}", params={"workspace": str(outside)}, headers=headers
            ).status_code
            == 403
        )
        assert client.delete(
            f"/v1/lessons/{lesson_id}", params={"workspace": str(tmp_path)}, headers=headers
        ).json() == {"deleted": True}
        assert client.get(
            "/v1/lessons", params={"workspace": str(tmp_path)}, headers=headers
        ).json() == {"lessons": []}


def test_web_and_computer_grants_are_explicit_per_task(tmp_path, monkeypatch):
    class Model:
        async def complete(self, messages):
            return '{"type":"final","content":"Ready."}'

    tools = WorkspaceTools(tmp_path)
    schemas = tools.schemas()
    schemas += [
        {"name": "browser_open", "arguments": {"url": "string"}},
        {"name": "desktop_windows", "arguments": {}},
    ]
    monkeypatch.setattr(tools, "schemas", lambda: schemas)
    agent = Agent(Model(), tools, MemoryStore(tmp_path / "memory.db"))
    monkeypatch.setattr("edith.server.build_agent", lambda *_: agent)
    settings = configuration(tmp_path)
    token = load_or_create_token(settings.data_dir)
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(create_app(settings)) as client:
        for grant in (False, True):
            response = client.post(
                "/v1/chat",
                headers=headers,
                json={
                    "message": "Ready",
                    "workspace": str(tmp_path),
                    "allow_network": grant,
                    "allow_computer": grant,
                    "learn": False,
                },
            )
            assert response.status_code == 200, response.text
            contract = agent.tasks.get(response.json()["task_id"]).contract
            assert contract.network_allowed is grant
            assert contract.computer_control_allowed is grant
            assert ("browser_open" in contract.allowed_tools) is grant
            assert ("desktop_windows" in contract.allowed_tools) is grant
            assert agent.sessions[contract.task_id].learn is False
