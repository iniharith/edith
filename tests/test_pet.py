from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edith.auth import load_or_create_token
from edith.config import Settings
from edith.server import create_app


@pytest.fixture
def pet(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("EDITH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("EDITH_WORKSPACES", str(tmp_path))
    settings = Settings.from_env()
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {load_or_create_token(settings.data_dir)}"}
    with TestClient(app) as client:
        yield client, headers


def test_pet_assets_are_served_without_device_grants(pet):
    client, headers = pet
    assert client.get("/pet/index.html").status_code == 200
    assert "<title>EDITH Pet</title>" in client.get("/pet/index.html").text
    assert client.get("/pet/pet.js").status_code == 200
    assert client.get("/pet/pet.css").status_code == 200
    # The pet still uses the paired-display API boundary.
    assert client.post("/v1/live/transcribe", content=b"\x00\x00").status_code == 401