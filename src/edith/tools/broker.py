from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from edith.contracts import PendingApproval, StructuredToolResult, TaskContract
from edith.observations import ObservationStore
from edith.security import ApprovalManager, AuditLog, EmergencyStop, PolicyEngine, Risk
from edith.tools.automation import AutomationTools
from edith.tools.workspace import ToolError, WorkspaceTools


@dataclass(frozen=True, slots=True)
class BrokerOutcome:
    result: StructuredToolResult | None = None
    pending: PendingApproval | None = None


class ToolBroker:
    _SKIP_DIRS = {
        ".git",
        ".venv",
        "node_modules",
        "dist",
        "build",
        "__pycache__",
        ".pytest_cache",
    }
    _RETRIEVE_BOUND = 200_000
    _ARGUMENTS: dict[str, set[str]] = {
        "list_files": {"pattern"},
        "list_folder": {"path"},
        "file_info": {"path"},
        "read_file": {"path", "start", "limit"},
        "search_text": {"pattern", "glob"},
        "create_file": {"path", "content"},
        "create_directory": {"path"},
        "replace_text": {"path", "old", "new"},
        "delete_file": {"path", "permanent"},
        "delete_directory": {"path", "permanent"},
        "rename_or_move": {"source", "destination"},
        "run_command": {"program", "args", "cwd"},
        "git_inspect": {"args"},
        "map_repository": set(),
        "find_symbols": {"query", "limit"},
        "retrieve_context": {"query", "limit"},
        "apply_patch": {"path", "expected_sha256", "replacements"},
        "file_sha256": {"path"},
        "verify_changes": {"paths"},
        "browser_open": {"url"},
        "browser_read": set(),
        "browser_click": {"target_id"},
        "browser_fill": {"target_id", "text"},
        "browser_close": set(),
        "desktop_windows": set(),
        "desktop_launch": {"app"},
        "desktop_screenshot": {"window_id"},
        "desktop_click": {"window_id", "x", "y"},
        "desktop_type": {"window_id", "text"},
        "desktop_key": {"window_id", "key"},
        "retrieve_observation": {"key"},
    }

    def __init__(
        self,
        tools: WorkspaceTools,
        approvals: ApprovalManager,
        policy: PolicyEngine,
        audit: AuditLog | None = None,
        emergency_stop: EmergencyStop | None = None,
        automation: AutomationTools | None = None,
        observation_store: ObservationStore | None = None,
    ) -> None:
        self.tools = tools
        self.approvals = approvals
        self.policy = policy
        self.audit = audit
        self.emergency_stop = emergency_stop
        self.automation = automation
        self.observation_store = observation_store

    def _snapshot(self) -> dict[str, tuple[int, int]]:
        snapshot: dict[str, tuple[int, int]] = {}
        for path in self.tools.workspace.rglob("*"):
            if len(snapshot) >= 10_000:
                break
            if any(part in self._SKIP_DIRS for part in path.parts):
                continue
            try:
                resolved = path.resolve(strict=True)
                if not resolved.is_relative_to(self.tools.workspace) or not resolved.is_file():
                    continue
                stat = resolved.stat()
                snapshot[path.relative_to(self.tools.workspace).as_posix()] = (
                    stat.st_size,
                    stat.st_mtime_ns,
                )
            except OSError:
                continue
        return snapshot

    @staticmethod
    def _changes(
        before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]
    ) -> list[str]:
        return sorted(
            path for path in before.keys() | after.keys() if before.get(path) != after.get(path)
        )

    def _validate(self, tool: str, arguments: dict[str, Any]) -> None:
        allowed = self._ARGUMENTS.get(tool)
        if allowed is None:
            raise ToolError(f"Unknown tool: {tool}")
        unknown = set(arguments) - allowed
        if unknown:
            raise ToolError(f"Unknown arguments for {tool}: {', '.join(sorted(unknown))}")
        if "args" in arguments and (
            not isinstance(arguments["args"], list)
            or any(not isinstance(item, str) for item in arguments["args"])
        ):
            raise ToolError("Command args must be a JSON array of strings")

    @staticmethod
    def is_verification_command(arguments: dict[str, Any]) -> bool:
        program = str(arguments.get("program", "")).lower()
        args = [str(item).lower() for item in arguments.get("args", [])]
        non_executing = {
            "-h",
            "--help",
            "--version",
            "--collect-only",
            "--co",
            "--fixtures",
            "--markers",
        }
        if any(item.split("=", 1)[0] in non_executing for item in args):
            return False
        if program == "pytest":
            return True
        if program in {"python", "py"}:
            return bool(args) and (
                args[0].startswith("test_")
                or args[0].endswith("_test.py")
                or args[:2] == ["-m", "pytest"]
            )
        if program == "npm":
            return bool(args) and args[0] in {"test", "run"} and "test" in args
        build_programs = {"cargo", "go", "gradle", "gradlew", "gradlew.bat", "dotnet"}
        return program in build_programs and any(
            item in {"test", "build", "check"} for item in args
        )

    def _retrieve_observation(
        self, task_id: str, arguments: dict[str, Any]
    ) -> StructuredToolResult:
        """Task-scoped recovery of one stored original behind a compression marker."""
        if self.observation_store is None:
            return StructuredToolResult(
                tool="retrieve_observation",
                arguments=arguments,
                exit_code=2,
                stderr="Observation retrieval is not enabled for this agent",
                diagnostics=[
                    "Compression is disabled, so no originals were replaced. "
                    "Use the ordinary tools for current evidence."
                ],
                security_classification=Risk.BLOCKED.value,
                verification_status="invalid_call",
            )
        key = arguments.get("key")
        if not isinstance(key, str) or not key:
            return StructuredToolResult(
                tool="retrieve_observation",
                arguments=arguments,
                exit_code=2,
                stderr="retrieve_observation requires the exact key from an "
                "<observations_compressed> marker",
                diagnostics=["Pass one `key` string copied from the marker."],
                security_classification=Risk.SAFE.value,
                verification_status="invalid_call",
            )
        original = self.observation_store.get(task_id, key)
        if original is None:
            return StructuredToolResult(
                tool="retrieve_observation",
                arguments=arguments,
                exit_code=2,
                stderr=(
                    f"No original observation found for key {key}. It was never "
                    "compressed in this task, or the bounded store already evicted or "
                    "expired it."
                ),
                diagnostics=[
                    "Re-observe the source (for example browser_read, or rerun the "
                    "source command) instead of reusing a stale key."
                ],
                security_classification=Risk.SAFE.value,
                verification_status="invalid_call",
            )
        stdout = original
        if len(stdout) > self._RETRIEVE_BOUND:
            stdout = stdout[: self._RETRIEVE_BOUND]
            return StructuredToolResult(
                tool="retrieve_observation",
                arguments=arguments,
                exit_code=0,
                stdout=stdout,
                stderr=(
                    f"Retrieved original truncated to {self._RETRIEVE_BOUND} chars "
                    f"(original was {len(original)})."
                ),
                changed_files=[],
                security_classification=Risk.SAFE.value,
                verification_status="observed",
            )
        return StructuredToolResult(
            tool="retrieve_observation",
            arguments=arguments,
            exit_code=0,
            stdout=stdout,
            changed_files=[],
            security_classification=Risk.SAFE.value,
            verification_status="observed",
        )

    async def invoke(
        self,
        task_id: str,
        contract: TaskContract,
        tool: str,
        arguments: dict[str, Any],
        *,
        call_id: str | None = None,
        approval_token: str | None = None,
    ) -> BrokerOutcome:
        try:
            self._validate(tool, arguments)
        except ToolError as exc:
            result = StructuredToolResult(
                tool=tool,
                arguments=arguments,
                exit_code=2,
                stderr=str(exc),
                diagnostics=[
                    "Correct the tool name or arguments using the available tool schemas. "
                    "No tool was executed."
                ],
                security_classification="blocked",
                verification_status="invalid_call",
            )
            if self.audit:
                self.audit.write("broker.tool_result", task_id, result.model_dump(mode="json"))
            return BrokerOutcome(result=result)
        if self.emergency_stop and self.emergency_stop.active:
            return BrokerOutcome(
                result=StructuredToolResult(
                    tool=tool,
                    arguments=arguments,
                    exit_code=130,
                    stderr="EDITH emergency stop is active",
                    security_classification="blocked",
                    verification_status="cancelled",
                )
            )
        decision = self.policy.decide(contract, tool, arguments)
        if decision.requires_confirmation:
            pending = PendingApproval(
                call_id=call_id
                or PendingApproval(tool=tool, arguments=arguments, reason=decision.reason).call_id,
                tool=tool,
                arguments=arguments,
                reason=decision.reason,
            )
            if not approval_token or not self.approvals.consume_call(
                approval_token, task_id, pending.call_id, tool, arguments
            ):
                return BrokerOutcome(pending=pending)
        elif not decision.allowed:
            return BrokerOutcome(
                result=StructuredToolResult(
                    tool=tool,
                    arguments=arguments,
                    exit_code=126,
                    stderr=decision.reason,
                    security_classification=decision.risk.value,
                    verification_status="blocked",
                )
            )

        if tool == "retrieve_observation":
            result = self._retrieve_observation(task_id, arguments)
            if self.audit:
                self.audit.write("broker.tool_result", task_id, result.model_dump(mode="json"))
            return BrokerOutcome(result=result)

        before = self._snapshot()
        try:
            if self.automation is not None and (
                tool.startswith("browser_") or tool.startswith("desktop_")
            ):
                raw = await self.automation.execute(tool, arguments)
            else:
                raw = await self.tools.execute(tool, arguments)
            exit_code = 0
            stdout = raw
            stderr = ""
            if tool in {"run_command", "git_inspect"}:
                command = json.loads(raw)
                exit_code = int(command["exit_code"])
                stdout = str(command["output"])
        except (ToolError, TypeError, ValueError, KeyError) as exc:
            exit_code = 1
            stdout = ""
            stderr = str(exc)
        after = self._snapshot()
        changed = self._changes(before, after)
        if exit_code:
            verification = "failed"
        elif changed:
            verification = "pending_independent_verification"
        elif (
            tool == "run_command" and self.is_verification_command(arguments)
        ) or tool == "verify_changes":
            verification = "passed"
        else:
            verification = "observed"
        result = StructuredToolResult(
            tool=tool,
            arguments=arguments,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            changed_files=changed,
            security_classification=decision.risk.value,
            verification_status=verification,
        )
        if self.audit:
            self.audit.write("broker.tool_result", task_id, result.model_dump(mode="json"))
        return BrokerOutcome(result=result)
