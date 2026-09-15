from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import psutil

from edith.training.providers import provider_for
from edith.training.registry import ModelRegistry


@dataclass(frozen=True, slots=True)
class JobResult:
    model: str
    output: str
    cached: bool
    latency_ms: int
    input_tokens_estimated: int
    output_tokens_estimated: int
    ram_bytes: int
    vram_bytes: int | None


class ModelJobQueue:
    """Serializes model work so only one heavy model can be active."""

    _CACHE_VERSION = 2

    def __init__(self, registry: ModelRegistry, cache_dir: Path) -> None:
        self.registry = registry
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()

    @staticmethod
    def _key(model: str, prompt: str, metadata: dict[str, Any]) -> str:
        value = json.dumps(
            [ModelJobQueue._CACHE_VERSION, model, prompt, metadata],
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    @staticmethod
    def _vram_bytes() -> int | None:
        try:
            process = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            used_mib = sum(int(line.strip()) for line in process.stdout.splitlines())
            return used_mib * 1024 * 1024
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    @staticmethod
    def _cached(path: Path) -> JobResult:
        data = json.loads(path.read_text(encoding="utf-8"))
        vram = data.get("vram_bytes")
        return JobResult(
            model=str(data["model"]),
            output=str(data["output"]),
            cached=True,
            latency_ms=int(data["latency_ms"]),
            input_tokens_estimated=int(data["input_tokens_estimated"]),
            output_tokens_estimated=int(data["output_tokens_estimated"]),
            ram_bytes=int(data["ram_bytes"]),
            vram_bytes=int(vram) if vram is not None else None,
        )

    async def submit(self, model_name: str, prompt: str, metadata: dict[str, Any]) -> JobResult:
        model = self.registry.get(model_name)
        key = self._key(model_name, prompt, metadata)
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            return self._cached(path)
        async with self._lock:
            if path.exists():
                return self._cached(path)
            started = time.perf_counter()
            output = await provider_for(model).generate(prompt, metadata)
            result = JobResult(
                model=model_name,
                output=output,
                cached=False,
                latency_ms=int((time.perf_counter() - started) * 1000),
                input_tokens_estimated=max(1, len(prompt) // 4),
                output_tokens_estimated=max(1, len(output) // 4),
                ram_bytes=psutil.Process().memory_info().rss,
                vram_bytes=self._vram_bytes(),
            )
            payload = asdict(result)
            payload.pop("cached")
            path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
            return result
