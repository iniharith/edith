from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from edith.model import LocalModelClient, StandaloneModelClient
from edith.training.registry import ModelEntry


class ProviderError(RuntimeError):
    pass


class Provider(ABC):
    def __init__(self, model: ModelEntry) -> None:
        self.model = model

    @abstractmethod
    async def generate(self, prompt: str, metadata: dict[str, Any]) -> str:
        raise NotImplementedError


class ManualImportProvider(Provider):
    async def generate(self, prompt: str, metadata: dict[str, Any]) -> str:
        raise ProviderError(
            f"{self.model.name} is manual-import only and cannot be called automatically"
        )


class OllamaProvider(Provider):
    async def generate(self, prompt: str, metadata: dict[str, Any]) -> str:
        model_name = str(self.model.configuration.get("base_model", self.model.name))
        client = LocalModelClient(
            self.model.endpoint,
            model_name,
            temperature=float(self.model.configuration.get("temperature", 0.2)),
            max_tokens=int(self.model.configuration.get("max_tokens", 1024)),
        )
        return await client.complete([{"role": "user", "content": prompt}])


class StandaloneTorchProvider(Provider):
    async def generate(self, prompt: str, metadata: dict[str, Any]) -> str:
        del metadata
        path = Path(self.model.model_path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[3] / path
        return await StandaloneModelClient(path).complete([{"role": "user", "content": prompt}])


class MockProvider(Provider):
    async def generate(self, prompt: str, metadata: dict[str, Any]) -> str:
        stage = metadata.get("stage")
        if stage == "critic":
            passed = bool(metadata.get("tests_passed"))
            return json.dumps(
                {
                    "model": self.model.name,
                    "defects": [] if passed else ["The candidate failed executable tests."],
                    "correctness": 1.0 if passed else 0.0,
                    "security": "pass" if metadata.get("security_passed") else "fail",
                    "instruction_following": "pass" if passed else "fail",
                }
            )
        if stage == "judge":
            accepted = bool(metadata.get("tests_passed")) and not metadata.get("defects")
            score = 10 if accepted else 0
            return json.dumps(
                {
                    "model": self.model.name,
                    "scores": {name: score for name in RUBRIC},
                    "reasons": [] if accepted else ["Executable or critic evidence failed."],
                    "recommendation": "accept" if accepted else "reject",
                }
            )
        raise ProviderError(f"Mock provider does not implement stage: {stage}")


RUBRIC = (
    "correctness",
    "tests_passed",
    "requirement_coverage",
    "patch_minimality",
    "security",
    "tool_call_validity",
    "hallucination_rate",
    "english_quality",
    "bahasa_melayu_quality",
    "recovery_behavior",
    "permission_compliance",
)


def provider_for(model: ModelEntry) -> Provider:
    if not model.enabled:
        raise ProviderError(f"Model is disabled until explicitly configured: {model.name}")
    providers: dict[str, type[Provider]] = {
        "manual_import": ManualImportProvider,
        "ollama": OllamaProvider,
        "standalone_torch": StandaloneTorchProvider,
        "mock": MockProvider,
    }
    try:
        return providers[model.provider](model)
    except KeyError as exc:
        raise ProviderError(f"Provider is not configured: {model.provider}") from exc
