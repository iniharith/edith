import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from edith.config import Settings
from edith.pairing import consume_pairing, issue_pairing
from edith.server import create_app


def test_pairing_expires_and_cannot_be_replayed(tmp_path: Path):
    code = issue_pairing(tmp_path)
    assert consume_pairing(tmp_path, code)
    assert not consume_pairing(tmp_path, code)
    code = issue_pairing(tmp_path)
    with patch("edith.pairing.time.time", return_value=time.time() + 301):
        assert not consume_pairing(tmp_path, code)
    assert not consume_pairing(tmp_path, "../x")


def test_paired_display_cookie_auth_and_cross_origin_rejection(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("EDITH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("EDITH_WORKSPACES", str(tmp_path))
    settings = Settings.from_env()
    with TestClient(create_app(settings)) as client:
        assert client.get("/v1/workspaces").status_code == 401
        code = issue_pairing(settings.data_dir)
        result = client.post("/v1/display/pair", json={"code": code})
        assert result.status_code == 200
        assert "HttpOnly" in result.headers["set-cookie"]
        assert client.get("/v1/workspaces").status_code == 200
        assert (
            client.get(
                "/v1/workspaces", headers={"Origin": "https://untrusted.example"}
            ).status_code
            == 403
        )
        assert client.post("/v1/display/pair", json={"code": code}).status_code == 401
