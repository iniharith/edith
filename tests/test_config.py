from pathlib import Path

import pytest

from edith.config import Settings
from edith.voice.config import VoiceConfig


def test_offline_configuration_rejects_remote_model(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        Settings(
            model="remote",
            model_base_url="https://example.com/v1",
            model_api_key="none",
            host="127.0.0.1",
            port=8765,
            allowed_workspaces=(tmp_path,),
            data_dir=tmp_path / "data",
            max_agent_steps=8,
            command_timeout_seconds=30,
        )


def test_voice_defaults_are_disabled_and_non_retaining() -> None:
    config = VoiceConfig()
    assert not config.enabled
    assert not config.microphone_allowed
    assert config.transcript_retention == "none"
    assert config.sample_rate == 16_000


def test_voice_environment_requires_explicit_permission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EDITH_VOICE_ENABLED", "true")
    monkeypatch.setenv("EDITH_MICROPHONE_ALLOWED", "true")
    monkeypatch.setenv("EDITH_VOICE_DEVICE", "2")
    config = VoiceConfig.from_env(tmp_path)
    assert config.enabled and config.microphone_allowed
    assert config.input_device == 2
    assert config.stt_model_path == (tmp_path / "models/voice/faster-whisper-base").resolve()


def test_voice_rejects_unsupported_sample_rate() -> None:
    with pytest.raises(ValueError, match="16000"):
        VoiceConfig(sample_rate=48_000)


def test_memory_defaults_are_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EDITH_INTERACTION_HISTORY", raising=False)
    settings = Settings.from_env()
    assert not settings.interaction_history_enabled
    assert settings.personal_memory_enabled
    assert not settings.allow_personal_memory_with_remote


def test_environment_defaults_to_standalone_edith(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "EDITH_MODEL",
        "EDITH_MODEL_BACKEND",
        "EDITH_MODEL_PATH",
        "EDITH_MODEL_BASE_URL",
        "EDITH_MODEL_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = Settings.from_env()
    assert settings.model == "edith"
    assert settings.model_backend == "standalone_torch"
    assert settings.model_base_url == ""


def test_plaintext_interaction_history_requires_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDITH_INTERACTION_HISTORY", "true")
    assert Settings.from_env().interaction_history_enabled


def _defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    for name in (
        "EDITH_BROWSER_PROVIDER",
        "EDITH_OBSERVATION_COMPRESSION",
        "EDITH_OBSERVATION_COMPRESSION_MIN_CHARS",
    ):
        monkeypatch.delenv(name, raising=False)
    return Settings.from_env()


def test_defaults_use_playwright_and_keep_compression_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _defaults(tmp_path, monkeypatch)
    assert settings.browser_provider == "playwright"
    assert not settings.observation_compression_enabled
    assert settings.observation_compression_min_chars == 6_000


def test_browser_provider_and_compression_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EDITH_BROWSER_PROVIDER", "browser_use")
    monkeypatch.setenv("EDITH_OBSERVATION_COMPRESSION", "true")
    monkeypatch.setenv("EDITH_OBSERVATION_COMPRESSION_MIN_CHARS", "4000")
    settings = Settings.from_env()
    assert settings.browser_provider == "browser_use"
    assert settings.observation_compression_enabled
    assert settings.observation_compression_min_chars == 4_000


def test_browser_provider_validates_choices(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="EDITH_BROWSER_PROVIDER"):
        Settings(
            model="edith",
            model_base_url="",
            model_api_key="",
            host="127.0.0.1",
            port=8765,
            allowed_workspaces=(tmp_path,),
            data_dir=tmp_path / "data",
            max_agent_steps=8,
            command_timeout_seconds=30,
            browser_provider="chrome_remote",
        )
