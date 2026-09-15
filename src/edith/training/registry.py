from __future__ import annotations

import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ModelRole(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    CRITIC = "critic"
    JUDGE = "judge"
    SPECIALIST = "specialist"


class ModelEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    provider: str
    endpoint: str = ""
    model_path: str = ""
    role: ModelRole
    license: str
    context_length: int = Field(ge=0)
    input_capabilities: set[str]
    output_capabilities: set[str]
    cost_per_million_tokens: float = Field(ge=0)
    privacy_classification: str
    offline_available: bool
    checksum: str = ""
    requests_per_minute: int = Field(ge=0)
    concurrent_requests: int = Field(ge=0, le=1)
    configuration: dict[str, Any]
    prompt_format: str
    enabled: bool = True

    @model_validator(mode="after")
    def validate_backend(self) -> ModelEntry:
        if self.provider == "manual_import" and self.endpoint:
            raise ValueError("Manual-import models must not define an endpoint")
        if self.provider == "ollama":
            host = (urlparse(self.endpoint).hostname or "").lower()
            if host not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("Offline Ollama entries must use a loopback endpoint")
        local_providers = {
            "ollama",
            "llama_cpp",
            "mock",
            "faster_whisper",
            "windows_sapi",
            "onnxruntime",
            "standalone_torch",
        }
        if self.offline_available and self.provider not in local_providers:
            raise ValueError("Offline models require a local backend")
        return self


class RegistryDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    models: list[ModelEntry]


class ModelRegistry:
    def __init__(self, document: RegistryDocument) -> None:
        names = [entry.name for entry in document.models]
        if len(names) != len(set(names)):
            raise ValueError("Model names must be unique")
        self.document = document
        self._models = {entry.name: entry for entry in document.models}

    @classmethod
    def load(cls, path: Path) -> ModelRegistry:
        with path.open("rb") as handle:
            return cls(RegistryDocument.model_validate(tomllib.load(handle)))

    def get(self, name: str) -> ModelEntry:
        try:
            return self._models[name]
        except KeyError as exc:
            raise KeyError(f"Model is not registered: {name}") from exc

    def by_role(self, role: ModelRole) -> list[ModelEntry]:
        return [entry for entry in self.document.models if entry.role == role]
