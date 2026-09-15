import base64
import io
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from edith.auth import load_or_create_token
from edith.config import Settings
from edith.server import create_app
from edith.voice.contracts import Transcript


@pytest.fixture
def hud(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("EDITH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("EDITH_WORKSPACES", str(tmp_path))
    settings = Settings.from_env()
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {load_or_create_token(settings.data_dir)}"}
    with TestClient(app) as client:
        yield client, headers


def test_hud_page_and_media_authentication(hud):
    client, headers = hud
    assert "<title>EDITH</title>" in client.get("/").text
    assert client.get("/hud/hud.js").status_code == 200
    assert client.post("/v1/live/transcribe", content=b"\x00\x00").status_code == 401
    assert client.post("/v1/live/observe", json={"image": "bad"}).status_code == 401
    assert client.post("/v1/live/transcribe", content=b"x", headers=headers).status_code == 400
    assert (
        client.post("/v1/live/transcribe", content=b"x" * 960002, headers=headers).status_code
        == 413
    )
    assert (
        client.post("/v1/live/observe", json={"image": "bad"}, headers=headers).status_code == 400
    )


def test_transcription_is_non_retained_and_emergency_stop_blocks_media(hud):
    client, headers = hud
    with patch(
        "edith.hud.FasterWhisperRecognizer.transcribe",
        return_value=Transcript("Hello", "en", 0.9, 10),
    ):
        result = client.post("/v1/live/transcribe", content=b"\x00\x00", headers=headers)
    assert result.json()["text"] == "Hello"
    assert result.json()["retained"] is False
    client.post("/v1/emergency-stop", headers=headers)
    assert (
        client.post("/v1/live/transcribe", content=b"\x00\x00", headers=headers).status_code == 409
    )


def test_camera_caption_uses_real_frame_payload_without_tool_execution(hud):
    client, headers = hud
    stream = io.BytesIO()
    Image.new("RGB", (16, 16), "blue").save(stream, format="JPEG")
    image = "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode()

    class Model:
        async def complete(self, messages):
            assert messages[1]["content"][1]["image_url"]["url"] == image
            return '{"type":"final","content":"A blue test image."}'

    with patch("edith.server.build_model", return_value=Model()):
        result = client.post("/v1/live/observe", json={"image": image}, headers=headers)
    assert result.status_code == 200
    assert result.json() == {"content": "A blue test image.", "retained": False}


def test_scene_text_accepts_display_wrappers_but_rejects_tools():
    from edith.hud import scene_reply

    assert scene_reply("A blue scene.") == "A blue scene."
    assert scene_reply('{"type":"caption","description":"Blue."}') == "Blue."
    with pytest.raises(ValueError):
        scene_reply('{"type":"tool","name":"read_file","arguments":{}}')
    with pytest.raises(ValueError):
        scene_reply('{"content":"one","description":"two"}')
    with pytest.raises(ValueError):
        scene_reply('{"content":')
