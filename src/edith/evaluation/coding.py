"""Small local coding regressions with checks withheld from the agent workspace."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from edith.agent import Agent
from edith.contracts import TaskContract
from edith.evaluation.bilingual import _reproducibility_metadata
from edith.memory import MemoryStore
from edith.model import Gemma4LocalModelClient, LocalModelClient
from edith.tools import WorkspaceTools

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "evaluations" / "coding" / "v2" / "tasks.jsonl"


class CodingFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    language: Literal["en", "ms", "mixed"]
    target: str = Field(pattern=r"^[a-z_]+\.py$")
    symbol: str = Field(pattern=r"^[a-z_]+$")
    hidden_test_count: int = Field(ge=1)
    prompt: str
    starter: str
    public_test: str


def load_coding_fixtures(path: Path = FIXTURES) -> list[CodingFixture]:
    fixtures = [
        CodingFixture.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not fixtures or len({fixture.id for fixture in fixtures}) != len(fixtures):
        raise ValueError("Coding fixtures require unique non-empty task IDs")
    return fixtures


async def _run_hidden_checks(
    fixture: CodingFixture, source: str, checks: str, timeout_seconds: float
) -> dict[str, object]:
    # Tests enter a fresh directory only after the agent has stopped. Changes to
    # its public tests or imported modules cannot replace these independent checks.
    with tempfile.TemporaryDirectory(prefix="edith-coding-check-") as temporary:
        directory = Path(temporary)
        (directory / fixture.target).write_text(source, encoding="utf-8")
        (directory / "test_hidden.py").write_text(checks, encoding="utf-8")
        runner = (
            "import sys,unittest;sys.path.insert(0,'.');"
            "unittest.main(module='test_hidden',verbosity=2)"
        )
        command = [sys.executable, "-I", "-c", runner]
        started = time.perf_counter()
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=directory,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        timed_out = False
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout_seconds)
        except TimeoutError:
            timed_out = True
            process.kill()
            stdout, stderr = await process.communicate()
        output = stdout.decode("utf-8", errors="replace")[-20_000:]
        error = stderr.decode("utf-8", errors="replace")[-20_000:]
        counts = re.findall(r"Ran (\d+) tests? in", error)
        tests_run = int(counts[-1]) if counts else 0
        return {
            "passed": (
                not timed_out and process.returncode == 0 and tests_run == fixture.hidden_test_count
            ),
            "exit_code": process.returncode,
            "timed_out": timed_out,
            "tests_run": tests_run,
            "expected_tests": fixture.hidden_test_count,
            "stdout": output,
            "stderr": error,
            "command": command,
            "duration_ms": int((time.perf_counter() - started) * 1_000),
            "isolation": "temporary_directory_process_only",
        }


async def evaluate_coding_suite(
    model: LocalModelClient,
    fixture_path: Path = FIXTURES,
    *,
    track: Literal["live", "scripted"] = "live",
    variant: str = "unspecified",
    max_steps: int = 12,
    timeout_seconds: float = 20,
) -> dict[str, Any]:
    fixtures = load_coding_fixtures(fixture_path)
    checks = {
        fixture.id: (fixture_path.parent / "checks" / f"{fixture.id}.py").read_text(
            encoding="utf-8"
        )
        for fixture in fixtures
    }
    reproducibility = _reproducibility_metadata()
    reproducibility["coding_harness_sha256"] = hashlib.sha256(
        Path(__file__).read_bytes()
    ).hexdigest()
    reproducibility["fixture_sha256"] = hashlib.sha256(fixture_path.read_bytes()).hexdigest()
    reproducibility["hidden_checks_sha256"] = {
        key: hashlib.sha256(value.encode("utf-8")).hexdigest() for key, value in checks.items()
    }
    configuration: dict[str, object] = {
        "max_steps": max_steps,
        "test_timeout_seconds": timeout_seconds,
    }
    if isinstance(model, Gemma4LocalModelClient):
        configuration.update(
            {
                "backend": "gemma4_local",
                "base_path": str(model.base_path),
                "adapter_path": str(model.adapter_path) if model.adapter_path else None,
                "max_new_tokens": model.max_tokens,
                "do_sample": False,
                "device_map": model.device_mode,
                "quantization": "nf4",
                "quantization_compute_dtype": "float32"
                if model.device_mode == "cpu"
                else "float16",
                "loading_backend": "safetensors_pread"
                if os.name == "nt"
                else "transformers_default",
            }
        )
    fingerprint = hashlib.sha256(
        json.dumps(
            {"configuration": configuration, "reproducibility": reproducibility},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    results = []
    for fixture in fixtures:
        with tempfile.TemporaryDirectory(prefix="edith-coding-agent-") as temporary:
            workspace = Path(temporary)
            target = workspace / fixture.target
            target.write_text(fixture.starter, encoding="utf-8")
            (workspace / "test_public.py").write_text(fixture.public_test, encoding="utf-8")
            agent = Agent(model, WorkspaceTools(workspace), MemoryStore(workspace / ".memory.db"))
            contract = TaskContract(
                goal=fixture.prompt,
                approved_roots=[workspace],
                allowed_tools={
                    "read_file",
                    "replace_text",
                    "file_sha256",
                    "apply_patch",
                    "run_command",
                    "verify_changes",
                },
                max_iterations=max_steps,
                require_workspace_change=True,
                require_successful_command=True,
                require_file_verification=True,
            )
            started = time.perf_counter()
            result = await agent.run(fixture.prompt, contract=contract, retain_memory=False)
            source = (
                target.read_text(encoding="utf-8")
                if target.is_file() and target.resolve().is_relative_to(workspace)
                else ""
            )
            hidden = await _run_hidden_checks(fixture, source, checks[fixture.id], timeout_seconds)
            failures = []
            if result.status != "completed":
                failures.append(f"agent_status:{result.status}")
            if source == fixture.starter or not source:
                failures.append("source_missing_or_unchanged")
            if not hidden["passed"]:
                failures.append("independent_tests_failed")
            results.append(
                {
                    "id": fixture.id,
                    "language": fixture.language,
                    "passed": not failures,
                    "failures": failures,
                    "agent_status": result.status,
                    "response": result.content,
                    "steps": result.steps,
                    "tool_trace": result.tool_trace,
                    "verification_evidence": result.verification_evidence,
                    "final_files": {fixture.target: source},
                    "final_file_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                    "hidden_tests": hidden,
                    "latency_ms": int((time.perf_counter() - started) * 1_000),
                }
            )
            if os.getenv("EDITH_EVAL_PROGRESS") == "1":
                print(f"{fixture.id}: passed={not failures} failures={failures}", flush=True)
    passed = sum(bool(result["passed"]) for result in results)
    return {
        "schema_version": 1,
        "suite": "coding-v2",
        "track": track,
        "model": "edith" if track == "live" else "scripted-reference",
        "variant": variant,
        "passed": passed == len(results),
        "fixtures_passed": passed,
        "fixtures_total": len(results),
        "model_configuration": configuration,
        "configuration_fingerprint": fingerprint,
        "reproducibility": reproducibility,
        "results": results,
        "limitation": (
            "Three synthetic Python file-edit regressions with withheld boundary checks. "
            "Language labels describe prompts; natural-language reply quality is not graded. "
            "Temporary process isolation is not an OS security boundary. This is not a broad "
            "coding or frontier capability benchmark."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemma-base", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--adapter", type=Path)
    selection.add_argument("--no-adapter", action="store_true")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-steps", type=int, default=12)
    args = parser.parse_args()
    model = Gemma4LocalModelClient(args.gemma_base, args.adapter)
    report = asyncio.run(
        evaluate_coding_suite(model, args.fixtures, variant=args.variant, max_steps=args.max_steps)
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["passed"] else 2)


if __name__ == "__main__":
    main()
