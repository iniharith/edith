from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Any


def _fingerprint(task_id: str, tool: str, arguments: dict[str, Any], call_id: str = "") -> str:
    canonical = json.dumps(
        {"task_id": task_id, "call_id": call_id, "tool": tool, "arguments": arguments},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ApprovalManager:
    def __init__(self) -> None:
        self._approvals: dict[str, tuple[str, float]] = {}

    def issue(
        self, task_id: str, tool: str, arguments: dict[str, Any], ttl_seconds: int = 300
    ) -> str:
        token = secrets.token_urlsafe(24)
        self._approvals[token] = (
            _fingerprint(task_id, tool, arguments),
            time.monotonic() + ttl_seconds,
        )
        return token

    def consume(self, token: str, task_id: str, tool: str, arguments: dict[str, Any]) -> bool:
        record = self._approvals.pop(token, None)
        if record is None:
            return False
        fingerprint, expires = record
        return time.monotonic() <= expires and secrets.compare_digest(
            fingerprint, _fingerprint(task_id, tool, arguments)
        )

    def issue_call(
        self,
        task_id: str,
        call_id: str,
        tool: str,
        arguments: dict[str, Any],
        ttl_seconds: int = 300,
    ) -> str:
        token = secrets.token_urlsafe(24)
        self._approvals[token] = (
            _fingerprint(task_id, tool, arguments, call_id),
            time.monotonic() + ttl_seconds,
        )
        return token

    def consume_call(
        self,
        token: str,
        task_id: str,
        call_id: str,
        tool: str,
        arguments: dict[str, Any],
    ) -> bool:
        record = self._approvals.pop(token, None)
        if record is None:
            return False
        fingerprint, expires = record
        return time.monotonic() <= expires and secrets.compare_digest(
            fingerprint, _fingerprint(task_id, tool, arguments, call_id)
        )


class EmergencyStop:
    def __init__(self, marker: Path) -> None:
        self.marker = marker

    @property
    def active(self) -> bool:
        return self.marker.exists()

    def activate(self) -> None:
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        self.marker.write_text("EDITH execution stopped\n", encoding="ascii")

    def clear(self) -> None:
        self.marker.unlink(missing_ok=True)
