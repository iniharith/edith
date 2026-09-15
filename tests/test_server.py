from pathlib import Path

from fastapi.testclient import TestClient

from edith.agent import Agent
from edith.auth import load_or_create_token
from edith.config import Settings
from edith.memory import MemoryStore
from edith.server import create_app
from edith.tools import WorkspaceTools


def settings(tmp_path: Path) -> Settings:
    return Settings(
        model="test-model",
        model_base_url="http://127.0.0.1:1/v1",
        model_api_key="local",
        host="127.0.0.1",
        port=8765,
        allowed_workspaces=(tmp_path,),
        data_dir=tmp_path / "data",
        max_agent_steps=2,
        command_timeout_seconds=5,
    )


def test_api_requires_local_token(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path))
    token = load_or_create_token(tmp_path / "data")
    with TestClient(app) as client:
        assert client.get("/v1/workspaces").status_code == 401
        response = client.get("/v1/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json() == {"workspaces": [str(tmp_path)]}


def test_authenticated_emergency_stop_lifecycle(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path))
    token = load_or_create_token(tmp_path / "data")
    headers = {"Authorization": f"Bearer {token}"}
    marker = tmp_path / "data" / "EMERGENCY_STOP"
    with TestClient(app) as client:
        assert client.post("/v1/emergency-stop", headers=headers).json() == {"active": True}
        assert marker.exists()
        assert client.delete("/v1/emergency-stop", headers=headers).json() == {"active": False}
    assert not marker.exists()


def test_non_loopback_binding_is_rejected(tmp_path: Path) -> None:
    local = settings(tmp_path)
    remote = Settings(
        model=local.model,
        model_base_url=local.model_base_url,
        model_api_key=local.model_api_key,
        host="0.0.0.0",
        port=local.port,
        allowed_workspaces=local.allowed_workspaces,
        data_dir=local.data_dir,
        max_agent_steps=local.max_agent_steps,
        command_timeout_seconds=local.command_timeout_seconds,
    )
    try:
        create_app(remote)
    except RuntimeError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("Non-loopback binding was accepted")


def test_task_api_approval_and_resume(tmp_path: Path, monkeypatch) -> None:
    class Model:
        def __init__(self) -> None:
            self.responses = iter(
                [
                    '{"type":"tool","name":"create_file","arguments":'
                    '{"path":"test_task.py","content":"print(1)\\n"}}',
                    '{"type":"tool","name":"run_command","arguments":'
                    '{"program":"python","args":["test_task.py"],"cwd":"."}}',
                    '{"type":"tool","name":"verify_changes","arguments":'
                    '{"paths":["test_task.py"]}}',
                    '{"type":"final","content":"Verified test_task.py."}',
                ]
            )

        async def complete(self, messages):
            return next(self.responses)

    local_settings = settings(tmp_path)
    agent = Agent(Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    monkeypatch.setattr("edith.server.build_agent", lambda *_: agent)
    app = create_app(local_settings)
    token = load_or_create_token(tmp_path / "data")
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        created = client.post(
            "/v1/tasks",
            headers=headers,
            json={
                "message": "Create test_task.py",
                "workspace": str(tmp_path),
                "allowed_tools": ["create_file", "run_command", "verify_changes"],
                "requires_confirmation": ["create_file"],
            },
        ).json()
        assert created["status"] == "waiting_approval"
        task_id = created["task_id"]
        call_id = created["pending_approval"]["call_id"]
        approval = client.post(
            f"/v1/tasks/{task_id}/approve",
            headers=headers,
            json={"call_id": call_id},
        ).json()
        resumed = client.post(
            f"/v1/tasks/{task_id}/resume",
            headers=headers,
            json={"approval_token": approval["approval_token"]},
        ).json()
        assert resumed["status"] == "completed"
        assert resumed["changed_files"] == ["test_task.py"]
        assert len(resumed["verification_evidence"]) >= 2
        assert client.get(f"/v1/tasks/{task_id}", headers=headers).status_code == 200


def test_api_returns_and_reuses_bilingual_conversation_metadata(
    tmp_path: Path, monkeypatch
) -> None:
    class Model:
        def __init__(self) -> None:
            self.responses = iter(
                [
                    '{"type":"final","content":"Ralat itu dalam parser.py."}',
                    '{"type":"final","content":"Baik, teruskan semakan parser.py."}',
                ]
            )

        async def complete(self, messages):
            return next(self.responses)

    agent = Agent(Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    monkeypatch.setattr("edith.server.build_agent", lambda *_: agent)
    app = create_app(settings(tmp_path))
    token = load_or_create_token(tmp_path / "data")
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        first = client.post(
            "/v1/chat",
            headers=headers,
            json={"message": "Kenapa ralat ini berlaku?", "workspace": str(tmp_path)},
        ).json()
        second = client.post(
            "/v1/chat",
            headers=headers,
            json={
                "message": "teruskan",
                "workspace": str(tmp_path),
                "conversation_id": first["conversation_id"],
            },
        ).json()
    assert first["language"] == "ms"
    assert second["language"] == "ms"
    assert second["conversation_id"] == first["conversation_id"]
