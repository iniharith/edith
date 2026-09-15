import asyncio
from pathlib import Path

from fastapi.testclient import TestClient
from test_server import settings

from edith.auth import load_or_create_token
from edith.display_sync import DisplayActivity
from edith.server import create_app


def test_notifications_wake_all_displays_and_replay_without_duplicates() -> None:
    async def check() -> None:
        activity = DisplayActivity()
        first = asyncio.create_task(activity.read(0))
        second = asyncio.create_task(activity.read(0))
        await asyncio.sleep(0)
        activity.publish("completed", "task-one", 3)
        results = await asyncio.wait_for(asyncio.gather(first, second), 1)
        assert results[0] == results[1]
        assert results[0]["events"][0]["task_id"] == "task-one"
        assert (await activity.read(1, 0))["events"] == []
        for _ in range(130):
            activity.publish("completed")
        replay = await activity.read(0, 0)
        assert replay["reset"] and len(replay["events"]) == 128
        assert (await activity.read(1000, 0))["reset"]

    asyncio.run(check())


def test_activity_authentication_and_emergency_stop_sync(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path))
    token = load_or_create_token(tmp_path / "data")
    with TestClient(app) as client:
        assert client.get("/v1/display/activity?wait=0").status_code == 401
        client.headers["Authorization"] = f"Bearer {token}"
        client.post("/v1/emergency-stop")
        result = client.get("/v1/display/activity?wait=0")
        assert result.headers["cache-control"] == "no-store"
        assert result.json()["events"][0]["status"] == "emergency_stop"
        assert result.json()["stopped"] is True
        assert client.get("/v1/display/activity?after=1&wait=0").json()["events"] == []
        assert client.get("/v1/display/activity?wait=30").status_code == 422
