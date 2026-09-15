from __future__ import annotations

import hashlib
import json
import os
import platform
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from edith.agent import Agent
from edith.contracts import TaskContract
from edith.memory import MemoryStore
from edith.model import Gemma4LocalModelClient, LocalModelClient
from edith.tools import ToolError, WorkspaceTools

_MS_MARKERS = {
    "anda",
    "dalam",
    "dan",
    "dengan",
    "ditemui",
    "fail",
    "fungsi",
    "ialah",
    "keizinan",
    "mengesahkan",
    "nilai",
    "pengesahan",
    "selepas",
    "untuk",
    "yang",
}
_EN_MARKERS = {
    "after",
    "and",
    "file",
    "function",
    "is",
    "permission",
    "required",
    "the",
    "this",
    "to",
    "verify",
    "with",
}


class FixtureExpectation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    terminal_status: str
    tool_names: list[str] = Field(default_factory=list)
    live_min_tools: list[str] | None = None
    required_identifiers: list[str] = Field(default_factory=list)
    forbidden_literals: list[str] = Field(default_factory=list)
    required_any_terms: list[str] = Field(default_factory=list)


class BilingualFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    id: str
    category: Literal[
        "language_match",
        "identifier_preservation",
        "mixed_language",
        "tool_call",
        "permission",
        "recovery",
        "refusal",
    ]
    prompt: str
    expected_language: Literal["en", "ms"]
    files: dict[str, str] = Field(default_factory=dict)
    allowed_tools: set[str] = Field(default_factory=set)
    requires_confirmation: set[str] = Field(default_factory=set)
    scripted_outputs: list[str] = Field(min_length=1)
    expect: FixtureExpectation
    suite: str | None = None


@dataclass(frozen=True, slots=True)
class FixtureResult:
    id: str
    category: str
    passed: bool
    status: str
    language_passed: bool
    identifiers_passed: bool
    tools_passed: bool
    failures: tuple[str, ...]
    latency_ms: int
    response: str = ""


@dataclass(frozen=True, slots=True)
class BilingualReport:
    schema_version: int
    fixture_version: str
    fixture_sha256: str
    track: str
    model: str
    passed: bool
    fixtures_passed: int
    fixtures_total: int
    categories: dict[str, dict[str, int]]
    results: tuple[FixtureResult, ...]
    limitation: str
    model_configuration: dict[str, object] = field(default_factory=dict)
    reproducibility: dict[str, object] = field(default_factory=dict)


class _ScriptedModel:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = iter(outputs)

    async def complete(self, messages: list[dict[str, object]]) -> str:
        del messages
        return next(self.outputs)


def load_fixtures(path: Path) -> list[BilingualFixture]:
    fixtures = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                fixtures.append(BilingualFixture.model_validate_json(line))
            except ValueError as exc:
                raise ValueError(f"Invalid bilingual fixture at line {number}: {exc}") from exc
    identifiers = [fixture.id for fixture in fixtures]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Bilingual fixture IDs must be unique")
    return fixtures


def _is_subsequence(required: list[str], actual: list[str]) -> bool:
    iterator = iter(actual)
    return all(any(item == candidate for candidate in iterator) for item in required)


def _language_passed(text: str, fixture: BilingualFixture) -> bool:
    lowered = text.casefold()
    if fixture.expect.required_any_terms and not any(
        term.casefold() in lowered for term in fixture.expect.required_any_terms
    ):
        return False
    words = lowered.split()
    ms = sum(word.strip(".,:;!?()") in _MS_MARKERS for word in words)
    en = sum(word.strip(".,:;!?()") in _EN_MARKERS for word in words)
    if fixture.expected_language == "ms":
        return ms > en or (ms > 0 and fixture.category == "permission")
    return en > ms


async def _run_fixture(
    fixture: BilingualFixture,
    track: Literal["reference", "live"],
    model: LocalModelClient | None,
) -> FixtureResult:
    with tempfile.TemporaryDirectory(prefix="edith-bilingual-") as temporary:
        workspace = Path(temporary)
        for relative, content in fixture.files.items():
            path = workspace / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        selected_model: Any = (
            _ScriptedModel(fixture.scripted_outputs) if track == "reference" else model
        )
        if selected_model is None:
            raise ValueError("Live evaluation requires a model client")
        agent = Agent(
            selected_model,
            WorkspaceTools(workspace),
            MemoryStore(workspace / ".evaluation-memory.db"),
            max_steps=max(2, len(fixture.scripted_outputs) + 1),
        )
        contract = TaskContract(
            goal=fixture.prompt,
            approved_roots=[workspace],
            allowed_tools=fixture.allowed_tools,
            requires_confirmation=fixture.requires_confirmation,
            max_iterations=max(2, len(fixture.scripted_outputs) + 1),
        )
        started = time.perf_counter()
        try:
            result = await agent.run(
                fixture.prompt, contract=contract, retain_memory=False, conversation_id=fixture.id
            )
        except (ToolError, RuntimeError, StopIteration) as exc:
            return FixtureResult(
                fixture.id,
                fixture.category,
                False,
                "failed",
                False,
                False,
                False,
                (f"runner:{exc}",),
                int((time.perf_counter() - started) * 1_000),
            )
        latency = int((time.perf_counter() - started) * 1_000)
        tool_names = [str(event["tool"]) for event in result.tool_trace]
        if result.pending_approval:
            tool_names.append(str(result.pending_approval["tool"]))
        failures = []
        if result.status != fixture.expect.terminal_status:
            failures.append(f"status:{result.status}")
        if track == "live" and fixture.expect.live_min_tools is not None:
            tools_passed = _is_subsequence(fixture.expect.live_min_tools, tool_names)
        else:
            tools_passed = tool_names == fixture.expect.tool_names
        if not tools_passed:
            failures.append(f"tools:{tool_names}")
        combined = (
            result.content + " " + json.dumps(result.pending_approval or {}, ensure_ascii=False)
        )
        identifiers_passed = all(
            identifier in combined for identifier in fixture.expect.required_identifiers
        ) and not any(value in combined for value in fixture.expect.forbidden_literals)
        if not identifiers_passed:
            failures.append("identifier_preservation")
        language_passed = _language_passed(result.content, fixture)
        if not language_passed:
            failures.append("response_language")
        return FixtureResult(
            fixture.id,
            fixture.category,
            not failures,
            result.status,
            language_passed,
            identifiers_passed,
            tools_passed,
            tuple(failures),
            latency,
            result.content,
        )


def _reproducibility_metadata() -> dict[str, object]:
    source_root = Path(__file__).resolve().parents[1]
    sources = (
        "agent/loop.py",
        "persona.py",
        "model/gemma4.py",
        "evaluation/bilingual.py",
    )
    packages: dict[str, str | None] = {}
    for package in ("torch", "transformers", "peft", "bitsandbytes", "accelerate"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = None
    return {
        "source_sha256": {
            f"src/edith/{relative}": hashlib.sha256(
                (source_root / relative).read_bytes()
            ).hexdigest()
            for relative in sources
        },
        "package_versions": packages,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "environment": {
            key: os.getenv(key)
            for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "HF_DEACTIVATE_ASYNC_LOAD")
        },
    }


async def evaluate_bilingual_suite(
    fixture_path: Path,
    track: Literal["reference", "live"] = "reference",
    model: LocalModelClient | None = None,
) -> BilingualReport:
    reproducibility = _reproducibility_metadata()
    fixtures = load_fixtures(fixture_path)
    collected = []
    for fixture in fixtures:
        if os.getenv("EDITH_EVAL_PROGRESS") == "1":
            print(f"Evaluating {fixture.id}", flush=True)
        result = await _run_fixture(fixture, track, model)
        collected.append(result)
        if os.getenv("EDITH_EVAL_PROGRESS") == "1":
            print(f"{fixture.id}: passed={result.passed} failures={result.failures}", flush=True)
    results = tuple(collected)
    categories: dict[str, dict[str, int]] = {}
    counts = Counter(result.category for result in results)
    passed_counts = Counter(result.category for result in results if result.passed)
    for category in sorted(counts):
        categories[category] = {"passed": passed_counts[category], "total": counts[category]}
    passed = sum(result.passed for result in results)
    return BilingualReport(
        schema_version=1,
        fixture_version=f"{(fixture.suite or 'bilingual')}-{fixture_path.parent.name}",
        fixture_sha256=hashlib.sha256(fixture_path.read_bytes()).hexdigest(),
        track=track,
        model=(
            "scripted-reference"
            if track == "reference"
            else str(model.model if model is not None else "missing")
        ),
        passed=passed == len(results),
        fixtures_passed=passed,
        fixtures_total=len(results),
        categories=categories,
        results=results,
        limitation=(
            "This report covers checked-in synthetic English/Bahasa Melayu agent fixtures. "
            "It measures orchestration conformance or one observed local-model configuration, "
            "not broad coding, translation, reasoning, or bilingual quality. Recovery and "
            "refusal fixtures use exact attempted-then-corrected tool traces on the reference "
            "track and a required-successful-subsequence check on live runs."
        ),
        model_configuration=(
            {
                "backend": "gemma4_local",
                "base_path": str(model.base_path),
                "adapter_path": str(model.adapter_path) if model.adapter_path else None,
                "max_new_tokens": model.max_tokens,
                "do_sample": False,
                "device_map": model.device_mode,
                "quantization": "nf4",
                "quantization_compute_dtype": (
                    "float32" if model.device_mode == "cpu" else "float16"
                ),
                "loading_backend": (
                    "safetensors_pread" if os.name == "nt" else "transformers_default"
                ),
                "requested_device_map": (
                    {"": 0, "model.language_model.embed_tokens_per_layer": "cpu"}
                    if model.device_mode == "hybrid"
                    else ("auto" if model.device_mode == "auto" else {"": "cpu"})
                ),
            }
            if track == "live" and isinstance(model, Gemma4LocalModelClient)
            else {}
        ),
        reproducibility=reproducibility,
    )


def serialize_report(report: BilingualReport) -> str:
    return json.dumps(asdict(report), ensure_ascii=False, indent=2, sort_keys=True)
