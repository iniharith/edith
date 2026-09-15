from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from edith.voice.capture import MicrophoneCapture
from edith.voice.config import VoiceConfig
from edith.voice.contracts import CapturedAudio
from edith.voice.stt import FasterWhisperRecognizer, SpeechRecognitionError
from edith.voice.tts import WindowsSapiSynthesizer


def test_microphone_permission_is_checked_before_optional_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_import(name: str):
        raise AssertionError(name)

    monkeypatch.setattr("edith.voice.capture.importlib.import_module", forbidden_import)
    with pytest.raises(PermissionError):
        MicrophoneCapture(VoiceConfig()).capture(SimpleNamespace(is_set=lambda: False))


def test_whisper_requires_a_configured_local_model(tmp_path: Path) -> None:
    recognizer = FasterWhisperRecognizer(
        VoiceConfig(stt_model_path=tmp_path / "missing", enabled=True, microphone_allowed=True)
    )
    audio = CapturedAudio(b"\x00\x00", 16_000, 1, True)
    with pytest.raises(SpeechRecognitionError, match="missing"):
        recognizer.transcribe(audio)


def test_whisper_uses_local_files_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    model_path = tmp_path / "model"
    model_path.mkdir()
    calls = {}

    class Model:
        def __init__(self, path: str, **kwargs) -> None:
            calls.update(path=path, **kwargs)

        def transcribe(self, samples, **kwargs):
            del samples, kwargs
            return [SimpleNamespace(text=" hello ", avg_logprob=-0.1)], SimpleNamespace(
                language="en", language_probability=0.9
            )

    real_import = __import__("importlib").import_module

    def fake_import(name: str):
        if name == "faster_whisper":
            return SimpleNamespace(WhisperModel=Model)
        return real_import(name)

    monkeypatch.setattr("edith.voice.stt.importlib.import_module", fake_import)
    recognizer = FasterWhisperRecognizer(
        VoiceConfig(stt_model_path=model_path, enabled=True, microphone_allowed=True)
    )
    result = recognizer.transcribe(CapturedAudio(b"\x01\x00" * 20, 16_000, 10, True))
    assert result.text == "hello"
    assert calls["local_files_only"] is True
    assert calls["device"] == "cpu"


def test_sapi_stop_kills_active_process() -> None:
    process = SimpleNamespace(returncode=None, killed=False)
    process.kill = lambda: setattr(process, "killed", True)
    synthesizer = WindowsSapiSynthesizer()
    synthesizer._process = process  # type: ignore[assignment]
    synthesizer.stop()
    assert process.killed
