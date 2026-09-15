from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from edith.training.records import CodingTask, ManualTeacherOutput, TestResult


class SandboxError(RuntimeError):
    pass


class SandboxEvaluator:
    """Temporary-directory process isolation, not an OS security boundary."""

    def __init__(self, timeout_seconds: int = 20) -> None:
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _safe_name(name: str) -> Path:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or not path.name:
            raise SandboxError(f"Unsafe fixture path: {name}")
        return path

    async def evaluate(self, task: CodingTask, candidate: ManualTeacherOutput) -> TestResult:
        if not task.test_command or task.test_command[0] not in {"python", "py"}:
            raise SandboxError("Milestone sandbox supports fixed Python tests only")
        with tempfile.TemporaryDirectory(prefix="edith-eval-") as directory:
            root = Path(directory)
            for name, content in {
                **task.starter_files,
                **candidate.files,
                **task.test_files,
            }.items():
                target = root / self._safe_name(name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8", newline="")
            script = self._safe_name(task.test_command[1]).as_posix()
            runner = (
                "import runpy,sys;sys.path.insert(0,'.');"
                f"runpy.run_path({json.dumps(script)},run_name='__main__')"
            )
            args = [sys.executable, "-I", "-c", runner]
            env = {
                "PATH": os.environ.get("PATH", ""),
                "PYTHONIOENCODING": "utf-8",
                "PYTHONDONTWRITEBYTECODE": "1",
                "NO_PROXY": "*",
            }
            started = time.perf_counter()
            process = await asyncio.create_subprocess_exec(
                *args,
                cwd=root,
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=self.timeout_seconds
                )
            except TimeoutError as exc:
                process.kill()
                await process.communicate()
                raise SandboxError("Candidate test timed out") from exc
            return TestResult(
                command=task.test_command,
                exit_code=int(process.returncode or 0),
                stdout=stdout.decode("utf-8", errors="replace")[-20_000:],
                stderr=stderr.decode("utf-8", errors="replace")[-20_000:],
                duration_ms=int((time.perf_counter() - started) * 1000),
                sandbox="temporary_directory_process_only",
            )
