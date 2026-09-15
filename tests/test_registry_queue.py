from pathlib import Path

import pytest

from edith.training.providers import ProviderError, provider_for
from edith.training.queue import ModelJobQueue
from edith.training.registry import ModelRegistry, ModelRole

ROOT = Path(__file__).resolve().parents[1]


def test_registry_has_manual_teacher_and_local_student() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    teacher = registry.get("gpt-5.6-luna-fast-manual")
    assert teacher.role == ModelRole.TEACHER
    assert teacher.provider == "manual_import"
    assert teacher.endpoint == ""
    assert registry.by_role(ModelRole.STUDENT)[0].offline_available


def test_registry_has_local_voice_specialists() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    stt = registry.get("faster-whisper-base-local")
    tts = registry.get("windows-sapi-local")
    assert stt.role == ModelRole.SPECIALIST
    assert stt.provider == "faster_whisper"
    assert stt.offline_available and stt.configuration["sample_rate"] == 16_000
    assert "audio" in stt.input_capabilities
    assert tts.provider == "windows_sapi"
    assert tts.offline_available and "audio" in tts.output_capabilities


def test_registry_has_local_multilingual_embedding_specialist() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    embedding = registry.get("multilingual-minilm-l12-v2-onnx")
    assert embedding.role == ModelRole.SPECIALIST
    assert embedding.provider == "onnxruntime"
    assert embedding.offline_available
    assert embedding.configuration["dimension"] == 384
    assert "bahasa_melayu" in embedding.input_capabilities


def test_registry_has_eligible_local_coding_bakeoff_candidate() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    candidate = registry.get("qwen2.5-coder:3b")
    assert candidate.role == ModelRole.STUDENT
    assert candidate.provider == "ollama"
    assert candidate.offline_available
    assert candidate.context_length == 4096
    assert candidate.configuration["bakeoff_candidate"]


@pytest.mark.asyncio
async def test_manual_teacher_cannot_be_called() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    provider = provider_for(registry.get("gpt-5.6-luna-fast-manual"))
    with pytest.raises(ProviderError, match="manual-import only"):
        await provider.generate("private context", {})


@pytest.mark.asyncio
async def test_queue_caches_and_serializes_mock_jobs(tmp_path: Path) -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    queue = ModelJobQueue(registry, tmp_path / "cache")
    metadata = {"stage": "critic", "tests_passed": True, "security_passed": True}
    first = await queue.submit("deterministic-critic", "review", metadata)
    second = await queue.submit("deterministic-critic", "review", metadata)
    assert not first.cached
    assert second.cached
    assert first.output == second.output
    assert first.ram_bytes > 0
