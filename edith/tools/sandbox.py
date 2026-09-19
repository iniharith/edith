"""Conservative process-level sandbox boundary for future coding tools.

This is not a container or VM. It reduces accidental risk through an explicit
allowlist, isolated working directory, timeout, and scrubbed environment.
"""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
from typing import Sequence

@dataclass(frozen=True)
class SandboxPolicy:
    workspace: Path
    allowed_commands: frozenset[str] = frozenset({"python", "python.exe"})
    timeout_seconds: int = 30
    network_enabled: bool = False

@dataclass(frozen=True)
class SandboxResult:
    allowed: bool
    return_code: int | None
    stdout: str = ""
    stderr: str = ""
    error: str = ""

class SandboxRunner:
    def __init__(self, policy: SandboxPolicy) -> None:
        self.policy = policy

    def run(self, command: Sequence[str]) -> SandboxResult:
        if not command:
            return SandboxResult(False, None, error="command cannot be empty")
        executable = Path(command[0]).name.lower()
        if executable not in {item.lower() for item in self.policy.allowed_commands}:
            return SandboxResult(False, None, error="command is not allowlisted")
        workspace = self.policy.workspace.resolve()
        workspace.mkdir(parents=True, exist_ok=True)
        safe_env = {"PATH": os.environ.get("PATH", ""), "PYTHONUNBUFFERED": "1"}
        try:
            completed = subprocess.run(list(command), cwd=workspace, env=safe_env, capture_output=True,
                                       text=True, timeout=self.policy.timeout_seconds, shell=False)
            return SandboxResult(True, completed.returncode, completed.stdout, completed.stderr)
        except subprocess.TimeoutExpired:
            return SandboxResult(True, None, error="sandbox command timed out")
        except OSError as exc:
            return SandboxResult(True, None, error=f"sandbox execution failed: {type(exc).__name__}")
