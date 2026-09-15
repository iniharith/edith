from __future__ import annotations

import hashlib
import os
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from edith.agent import Agent
from edith.config import Settings
from edith.learning import LessonStore
from edith.memory import MemoryStore, PersonalMemoryStore, WindowsDataProtector
from edith.model import Gemma4LocalModelClient, LocalModelClient, StandaloneModelClient
from edith.observations import ObservationCompressor
from edith.repository import RepositoryIndex
from edith.retrieval import OnnxMultilingualEmbedder
from edith.security import AuditLog, EmergencyStop
from edith.tools import ToolError, WorkspaceTools
from edith.tools.automation import AutomationTools
from edith.voice.capture import MicrophoneCapture
from edith.voice.config import VoiceConfig
from edith.voice.contracts import VoiceState
from edith.voice.session import VoiceSession
from edith.voice.stt import FasterWhisperRecognizer
from edith.voice.transcripts import TranscriptStore
from edith.voice.tts import WindowsSapiSynthesizer


def approved_workspace(requested: str | Path, allowed: tuple[Path, ...]) -> Path:
    try:
        workspace = Path(requested).expanduser().resolve(strict=True)
    except FileNotFoundError as exc:
        raise ToolError("Workspace does not exist") from exc
    if not workspace.is_dir():
        raise ToolError("Workspace is not a directory")
    all_folders = os.getenv("EDITH_ALLOW_ALL_FOLDERS", "false").lower() in {
        "1",
        "true",
        "yes",
    }
    if workspace not in allowed and not all_folders:
        choices = ", ".join(str(path) for path in allowed)
        raise ToolError(f"Workspace is not approved. Allowed: {choices}")
    return workspace


def build_repository_index(settings: Settings, workspace: Path) -> RepositoryIndex:
    workspace_id = hashlib.sha256(str(workspace).encode("utf-8")).hexdigest()[:20]
    embedder = None
    if settings.semantic_retrieval_enabled and settings.embedding_model_path.is_dir():
        embedder = OnnxMultilingualEmbedder(
            settings.embedding_model_path, settings.embedding_manifest_path
        )
    return RepositoryIndex(
        settings.data_dir / "repositories" / f"{workspace_id}.db", workspace, embedder
    )


def build_agent(settings: Settings, workspace: Path) -> Agent:
    model = build_model(settings)
    repository_index = build_repository_index(settings, workspace)
    embedder = repository_index.embedder
    tools = WorkspaceTools(
        workspace,
        settings.command_timeout_seconds,
        repository_index=repository_index,
    )
    memory = MemoryStore(settings.data_dir / "edith.db")
    model_host = (urlparse(settings.model_base_url).hostname or "").lower()
    model_is_local = model_host in {"127.0.0.1", "localhost", "::1"}
    personal_memory = None
    if (
        settings.personal_memory_enabled
        and embedder is not None
        and (model_is_local or settings.allow_personal_memory_with_remote)
    ):
        personal_memory = PersonalMemoryStore(
            settings.data_dir / "personal-memory.db", WindowsDataProtector(), embedder
        )
    return Agent(
        model,
        tools,
        memory,
        settings.max_agent_steps,
        audit=AuditLog(settings.data_dir / "audit.jsonl"),
        emergency_stop=EmergencyStop(settings.data_dir / "EMERGENCY_STOP"),
        personal_memory=personal_memory,
        interaction_history_enabled=settings.interaction_history_enabled,
        lessons=LessonStore(settings.data_dir / "lessons.db", WindowsDataProtector())
        if settings.learning_enabled
        else None,
        automation=AutomationTools(
            workspace, browser_provider=settings.browser_provider
        )
        if settings.automation_enabled
        else None,
        observations=ObservationCompressor(
            enabled=settings.observation_compression_enabled,
            min_chars=settings.observation_compression_min_chars,
        )
        if settings.observation_compression_enabled
        else None,
    )


def build_model(settings: Settings) -> LocalModelClient:
    if settings.model_backend == "standalone_torch":
        return StandaloneModelClient(settings.model_path)
    if settings.model_backend == "gemma4_local":
        return Gemma4LocalModelClient(settings.gemma_base_path, settings.gemma_adapter_path)
    if settings.model_backend == "ollama":
        return LocalModelClient(settings.model_base_url, settings.model, settings.model_api_key)
    raise ValueError(f"Unsupported EDITH model backend: {settings.model_backend}")


def build_voice_session(
    settings: Settings,
    workspace: Path,
    voice_config: VoiceConfig,
    on_state: Callable[[VoiceState], None] | None = None,
) -> VoiceSession:
    return VoiceSession(
        voice_config,
        MicrophoneCapture(voice_config),
        FasterWhisperRecognizer(voice_config),
        WindowsSapiSynthesizer(voice_config.tts_voice, voice_config.tts_rate),
        build_agent(settings, workspace),
        TranscriptStore(settings.data_dir / "voice-transcripts.db"),
        on_state,
    )
