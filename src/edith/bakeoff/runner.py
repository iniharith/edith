from __future__ import annotations

import hashlib
import json
import platform
import statistics
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import psutil

from edith.config import Settings
from edith.evaluation.bilingual import BilingualReport, evaluate_bilingual_suite
from edith.model import LocalModelClient, StandaloneModelClient
from edith.training.registry import ModelEntry, ModelRegistry, ModelRole


class BakeoffError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class CandidateResult:
    name: str
    checksum: str
    passed: bool
    fixtures_passed: int
    fixtures_total: int
    median_latency_ms: float
    p95_latency_ms: float
    output_tokens_per_second_estimated: float | None
    process_rss_bytes_before: int
    process_rss_bytes_after: int
    gpu_bytes_before: int | None
    gpu_bytes_peak: int | None
    gpu_bytes_delta: int | None
    report: BilingualReport


@dataclass(frozen=True, slots=True)
class BakeoffReport:
    schema_version: int
    suite: str
    fixture_sha256: str
    registry_sha256: str
    generated_at: str
    environment: dict[str, Any]
    candidates: tuple[CandidateResult, ...]
    limitation: str


def _gpu_bytes() -> int | None:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return sum(int(line.strip()) for line in result.stdout.splitlines()) * 1024 * 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _environment() -> dict[str, Any]:
    gpu = None
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        gpu = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "ram_total_bytes": psutil.virtual_memory().total,
        "gpu": gpu,
        "measurement": (
            "wall latency per fixture; process RSS is the runner process; GPU is total-device delta"
        ),
    }


class _MeasuredClient:
    def __init__(self, client: LocalModelClient) -> None:
        self.client = client
        self.model = client.model
        self.latencies: list[int] = []
        self.output_characters = 0
        self.gpu_peak: int | None = _gpu_bytes()

    async def complete(self, messages: list[dict[str, Any]]) -> str:
        started = time.perf_counter()
        output = await self.client.complete(messages)
        self.latencies.append(int((time.perf_counter() - started) * 1_000))
        self.output_characters += len(output)
        sample = _gpu_bytes()
        if sample is not None:
            self.gpu_peak = max(self.gpu_peak or sample, sample)
        return output


def _eligible(registry: ModelRegistry, names: list[str]) -> list[ModelEntry]:
    candidates = []
    for name in names:
        entry = registry.get(name)
        if (
            entry.role != ModelRole.STUDENT
            or entry.provider not in {"ollama", "standalone_torch"}
            or not entry.offline_available
        ):
            raise BakeoffError(f"Candidate is not an eligible local student: {name}")
        if entry.context_length < 4096:
            raise BakeoffError(f"Candidate does not meet the 4K context requirement: {name}")
        candidates.append(entry)
    if len(candidates) < 2:
        raise BakeoffError("Bake-off requires at least two distinct registered candidates")
    return candidates


async def run_bakeoff(
    settings: Settings,
    registry_path: Path,
    fixtures: Path,
    candidates: list[str],
) -> BakeoffReport:
    registry = ModelRegistry.load(registry_path)
    entries = _eligible(registry, candidates)
    results = []
    for entry in entries:
        before_gpu = _gpu_bytes()
        before_rss = psutil.Process().memory_info().rss
        client: LocalModelClient
        if entry.provider == "standalone_torch":
            model_path = Path(entry.model_path)
            if not model_path.is_absolute():
                model_path = registry_path.resolve().parents[1] / model_path
            client = StandaloneModelClient(model_path)
        else:
            client = LocalModelClient(
                entry.endpoint,
                entry.name,
                settings.model_api_key,
                timeout=180,
                temperature=0.0,
                max_tokens=512,
                json_mode=True,
            )
        measured = _MeasuredClient(client)
        if not await measured.client.health():
            raise BakeoffError(f"Candidate endpoint is unavailable: {entry.name}")
        report = await evaluate_bilingual_suite(fixtures, "live", measured)  # type: ignore[arg-type]
        after_rss = psutil.Process().memory_info().rss
        median = statistics.median(measured.latencies) if measured.latencies else 0.0
        p95 = (
            sorted(measured.latencies)[max(0, int(len(measured.latencies) * 0.95) - 1)]
            if measured.latencies
            else 0.0
        )
        elapsed_seconds = sum(measured.latencies) / 1_000
        tokens_per_second = (
            (measured.output_characters / 4) / elapsed_seconds if elapsed_seconds > 0 else None
        )
        peak = measured.gpu_peak
        results.append(
            CandidateResult(
                entry.name,
                entry.checksum,
                report.passed,
                report.fixtures_passed,
                report.fixtures_total,
                median,
                p95,
                tokens_per_second,
                before_rss,
                after_rss,
                before_gpu,
                peak,
                peak - before_gpu if peak is not None and before_gpu is not None else None,
                report,
            )
        )
    return BakeoffReport(
        1,
        "bilingual-v1-agent",
        hashlib.sha256(fixtures.read_bytes()).hexdigest(),
        hashlib.sha256(registry_path.read_bytes()).hexdigest(),
        time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        _environment(),
        tuple(results),
        (
            "This initial offline bake-off compares registered local Ollama candidates on 10 "
            "synthetic bilingual agent fixtures. It records observed action/tool conformance and "
            "coarse latency/RSS/total-GPU measurements, not broad coding quality or "
            "candidate-attributed peak model memory. No candidate is selected unless future "
            "expanded coding and context suites also meet documented hard gates."
        ),
    )


def serialize(report: BakeoffReport) -> str:
    return json.dumps(asdict(report), ensure_ascii=False, indent=2, sort_keys=True)
