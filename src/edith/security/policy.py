from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from edith.contracts import TaskContract
from edith.security.fsguard import is_within_roots


class Risk(StrEnum):
    SAFE = "safe"
    CAREFUL = "careful"
    DANGEROUS = "dangerous"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    requires_confirmation: bool
    risk: Risk
    reason: str


class PolicyEngine:
    _READ_ONLY = {
        "list_files",
        "list_folder",
        "file_info",
        "read_file",
        "search_text",
        "git_inspect",
        "map_repository",
        "find_symbols",
        "retrieve_context",
        "file_sha256",
        "verify_changes",
    }
    _MUTATING = {
        "create_file",
        "create_directory",
        "replace_text",
        "apply_patch",
        "run_command",
    }
    _DESTRUCTIVE = {"delete_file", "delete_directory", "rename_or_move"}
    _PATH_MUTATIONS = {
        "create_file",
        "create_directory",
        "replace_text",
        "apply_patch",
        "delete_file",
        "delete_directory",
        "rename_or_move",
    }
    _NETWORK_READ = {"browser_read", "browser_click", "browser_close"}
    _NETWORK_SENSITIVE = {"browser_open", "browser_fill"}
    _COMPUTER_CONTROL = {
        "desktop_windows",
        "desktop_screenshot",
        "desktop_launch",
        "desktop_click",
        "desktop_type",
        "desktop_key",
    }

    @staticmethod
    def _path_outside_roots(arguments: dict[str, Any], roots: list[Path]) -> bool:
        for key in ("path", "source", "destination"):
            value = arguments.get(key)
            if (
                isinstance(value, str)
                and Path(value).expanduser().is_absolute()
                and not is_within_roots(value, roots)
            ):
                return True
        return False

    def decide(self, contract: TaskContract, tool: str, arguments: dict[str, Any]) -> Decision:
        if tool not in contract.allowed_tools:
            return Decision(False, False, Risk.BLOCKED, "Tool is not allowed by the task contract")
        if tool == "retrieve_observation":
            return Decision(
                True,
                False,
                Risk.SAFE,
                "Task-scoped retrieval of a previously observed original",
            )
        if tool in self._NETWORK_READ:
            if not contract.network_allowed:
                return Decision(
                    False, False, Risk.BLOCKED, "Web tools require an opt-in network-enabled task"
                )
            return Decision(True, False, Risk.CAREFUL, "Session-bound observation of an open page")
        if tool in self._NETWORK_SENSITIVE:
            if not contract.network_allowed:
                return Decision(
                    False, False, Risk.BLOCKED, "Web tools require an opt-in network-enabled task"
                )
            return Decision(
                False,
                True,
                Risk.DANGEROUS,
                "Exact-argument confirmation is required for web actions",
            )
        if tool in self._COMPUTER_CONTROL:
            if not contract.computer_control_allowed:
                return Decision(
                    False,
                    False,
                    Risk.BLOCKED,
                    "Computer control requires an opt-in automation task",
                )
            return Decision(
                False,
                True,
                Risk.DANGEROUS,
                "Exact-argument confirmation is required for desktop control",
            )
        if tool in contract.requires_confirmation:
            return Decision(False, True, Risk.DANGEROUS, "Exact-argument confirmation is required")
        if tool in self._READ_ONLY:
            return Decision(True, False, Risk.SAFE, "Read-only file or workspace operation")
        if tool in self._DESTRUCTIVE:
            return Decision(
                False,
                True,
                Risk.DANGEROUS,
                "Exact-argument confirmation is required for file deletion, rename, or move",
            )
        if tool in self._PATH_MUTATIONS and self._path_outside_roots(
            arguments, contract.approved_roots
        ):
            return Decision(
                False,
                True,
                Risk.DANGEROUS,
                "Exact-argument confirmation is required for changes outside approved folders",
            )
        if tool in self._MUTATING:
            if tool == "run_command" and any(
                word in {str(item).lower() for item in arguments.get("args", [])}
                for word in ("delete", "remove", "clean", "reset", "publish", "deploy")
            ):
                return Decision(False, True, Risk.DANGEROUS, "Potentially destructive command")
            return Decision(True, False, Risk.CAREFUL, "Workspace mutation allowed by contract")
        return Decision(False, False, Risk.BLOCKED, "Unknown tool")
