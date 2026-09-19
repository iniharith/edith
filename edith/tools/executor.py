"""Permission-aware tool execution boundary.

This module deliberately does not create a shell, browser, or network client.
Adapters must be registered explicitly and are audited before invocation.
"""
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Callable

from .permissions import PermissionLevel
from .registry import ToolRegistry
from edith.core.validation import validate_arguments

@dataclass(frozen=True)
class ToolResult:
    tool: str
    success: bool
    value: Any = None
    error: str = ""
    requires_confirmation: bool = False

class SafeToolExecutor:
    def __init__(self, registry: ToolRegistry, audit_path: str | Path, emergency_stop: bool = False) -> None:
        self.registry = registry
        self.audit_path = Path(audit_path)
        self.emergency_stop = emergency_stop

    def execute(self, name: str, arguments: dict[str, Any], *, approved: bool = False) -> ToolResult:
        try:
            spec = self.registry.spec(name)
        except KeyError:
            return ToolResult(name, False, error="tool is not registered")
        if self.emergency_stop:
            return self._finish(ToolResult(name, False, error="emergency stop is active"), arguments)
        if not isinstance(arguments, dict):
            return self._finish(ToolResult(name, False, error="arguments must be an object"), arguments)
        try:
            validate_arguments(arguments, spec.input_schema)
        except (TypeError, ValueError) as exc:
            return self._finish(ToolResult(name, False, error=str(exc)), arguments)
        if spec.external_effect and spec.permission in {PermissionLevel.CONFIRM, PermissionLevel.TRUSTED_AUTOMATION} and not approved:
            return self._finish(ToolResult(name, False, error="explicit approval required", requires_confirmation=True), arguments)
        handler = self.registry.handler(name)
        if handler is None:
            return self._finish(ToolResult(name, False, error="tool adapter has no handler"), arguments)
        attempts = spec.max_retries + 1
        for attempt in range(attempts):
            try:
                return self._finish(ToolResult(name, True, value=handler(**arguments)), arguments)
            except Exception as exc:  # adapters must return failure records, never leak execution errors
                if attempt == attempts - 1:
                    return self._finish(ToolResult(name, False, error=f"adapter failed: {type(exc).__name__}"), arguments)
        return self._finish(ToolResult(name, False, error="tool execution failed"), arguments)

    def _finish(self, result: ToolResult, arguments: dict[str, Any]) -> ToolResult:
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"tool": result.tool, "success": result.success, "error": result.error,
                                     "requires_confirmation": result.requires_confirmation,
                                     "argument_keys": sorted(arguments)}) + "\n")
        return result
