from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _workspace_list(value: str | None) -> tuple[Path, ...]:
    if not value:
        return (Path.cwd().resolve(),)
    roots = []
    for item in value.split(os.pathsep):
        if item.strip():
            roots.append(Path(item.strip()).expanduser().resolve())
    if not roots:
        raise ValueError("EDITH_WORKSPACES must contain at least one path")
    return tuple(roots)


@dataclass(frozen=True, slots=True)
class Settings:
    model: str
    model_base_url: str
    model_api_key: str
    host: str
    port: int
    allowed_workspaces: tuple[Path, ...]
    data_dir: Path
    max_agent_steps: int
    command_timeout_seconds: int
    model_backend: str = "ollama"
    model_path: Path = Path("models/edith/edith-v2/checkpoint.pt")
    gemma_base_path: Path = Path("models/base/gemma-4-E2B-it")
    gemma_adapter_path: Path = Path("models/adapters/edith-v0.13")
    offline_mode: bool = True
    allow_remote_models: bool = False
    embedding_model_path: Path = Path("models/embeddings/multilingual-minilm-l12-v2")
    embedding_manifest_path: Path = Path("models/manifests/multilingual-minilm-l12-v2.json")
    semantic_retrieval_enabled: bool = True
    personal_memory_enabled: bool = True
    allow_personal_memory_with_remote: bool = False
    interaction_history_enabled: bool = False
    learning_enabled: bool = True
    automation_enabled: bool = True
    browser_provider: str = "playwright"
    observation_compression_enabled: bool = False
    observation_compression_min_chars: int = 6_000

    def __post_init__(self) -> None:
        if self.browser_provider not in {"playwright", "browser_use"}:
            raise ValueError("EDITH_BROWSER_PROVIDER must be playwright or browser_use")
        if self.observation_compression_min_chars < 0:
            raise ValueError("EDITH_OBSERVATION_COMPRESSION_MIN_CHARS must not be negative")
        if self.model_backend not in {"standalone_torch", "gemma4_local"}:
            host = (urlparse(self.model_base_url).hostname or "").lower()
            if self.offline_mode and host not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("Offline mode requires a loopback model endpoint")
            if host not in {"127.0.0.1", "localhost", "::1"} and not self.allow_remote_models:
                raise ValueError("Remote model endpoints require EDITH_ALLOW_REMOTE_MODELS=true")

    @classmethod
    def from_env(cls) -> Settings:
        root = _project_root()
        return cls(
            model=os.getenv("EDITH_MODEL", "edith"),
            model_base_url=os.getenv("EDITH_MODEL_BASE_URL", "").rstrip("/"),
            model_api_key=os.getenv("EDITH_MODEL_API_KEY", ""),
            host=os.getenv("EDITH_HOST", "127.0.0.1"),
            port=int(os.getenv("EDITH_PORT", "8765")),
            allowed_workspaces=_workspace_list(os.getenv("EDITH_WORKSPACES")),
            data_dir=Path(os.getenv("EDITH_DATA_DIR", root / "data")).resolve(),
            max_agent_steps=max(1, min(16, int(os.getenv("EDITH_MAX_STEPS", "8")))),
            command_timeout_seconds=max(
                5, min(600, int(os.getenv("EDITH_COMMAND_TIMEOUT", "120")))
            ),
            model_backend=os.getenv("EDITH_MODEL_BACKEND", "standalone_torch"),
            model_path=Path(
                os.getenv(
                    "EDITH_MODEL_PATH", root / "models" / "edith" / "edith-v2" / "checkpoint.pt"
                )
            ).resolve(),
            gemma_base_path=Path(
                os.getenv("EDITH_GEMMA_BASE_PATH", root / "models" / "base" / "gemma-4-E2B-it")
            ).resolve(),
            gemma_adapter_path=Path(
                os.getenv(
                    "EDITH_GEMMA_ADAPTER_PATH",
                    root / "models" / "adapters" / "edith-v0.13",
                )
            ).resolve(),
            offline_mode=os.getenv("EDITH_OFFLINE", "true").lower() == "true",
            allow_remote_models=os.getenv("EDITH_ALLOW_REMOTE_MODELS", "false").lower() == "true",
            embedding_model_path=Path(
                os.getenv(
                    "EDITH_EMBEDDING_MODEL_PATH",
                    root / "models" / "embeddings" / "multilingual-minilm-l12-v2",
                )
            ).resolve(),
            embedding_manifest_path=Path(
                os.getenv(
                    "EDITH_EMBEDDING_MANIFEST_PATH",
                    root / "models" / "manifests" / "multilingual-minilm-l12-v2.json",
                )
            ).resolve(),
            semantic_retrieval_enabled=os.getenv("EDITH_SEMANTIC_RETRIEVAL", "true").lower()
            == "true",
            personal_memory_enabled=os.getenv("EDITH_PERSONAL_MEMORY", "true").lower() == "true",
            allow_personal_memory_with_remote=os.getenv(
                "EDITH_ALLOW_REMOTE_PERSONAL_MEMORY", "false"
            ).lower()
            == "true",
            interaction_history_enabled=os.getenv("EDITH_INTERACTION_HISTORY", "false").lower()
            == "true",
            learning_enabled=os.getenv("EDITH_LEARNING", "true").lower() == "true",
            automation_enabled=os.getenv("EDITH_AUTOMATION", "true").lower() == "true",
            browser_provider=os.getenv("EDITH_BROWSER_PROVIDER", "playwright").lower(),
            observation_compression_enabled=os.getenv(
                "EDITH_OBSERVATION_COMPRESSION", "false"
            ).lower()
            == "true",
            observation_compression_min_chars=max(
                0, int(os.getenv("EDITH_OBSERVATION_COMPRESSION_MIN_CHARS", "6000"))
            ),
        )
