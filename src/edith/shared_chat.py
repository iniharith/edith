"""Session-only shared display conversations. No disk history or model dependencies."""

from __future__ import annotations

import asyncio
import secrets
from collections import deque
from contextlib import suppress
from typing import Any


class SharedChat:
    def __init__(self) -> None:
        self.id = secrets.token_urlsafe(16)
        self.stream_id = secrets.token_urlsafe(16)
        self.revision = 0
        self.messages: deque[dict[str, str]] = deque(maxlen=80)
        self.result: dict[str, Any] | None = None
        self.busy = False
        self.task_id: str | None = None
        self.changed = asyncio.Event()

    def notify(self) -> None:
        self.revision += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def append(self, role: str, content: str) -> None:
        self.messages.append({"id": secrets.token_urlsafe(12), "role": role, "content": content})

    def begin(self, content: str | None = None, *, continuing: bool = False) -> None:
        if self.busy:
            raise ValueError("This shared conversation already has a running request")
        if (
            not continuing
            and self.result
            and self.result["status"] in {"waiting_input", "waiting_approval"}
        ):
            raise ValueError("Finish or cancel the pending task before sending a new message")
        self.busy = True
        if not continuing:
            self.task_id = None
        if content is not None:
            self.append("user", content)
        self.notify()

    def finish(self, result: dict[str, Any]) -> None:
        cleaned = {key: value for key, value in result.items() if key != "tool_trace"}
        identical = self.result == cleaned
        if identical and not self.busy:
            return
        self.busy = False
        self.result = cleaned
        if not identical:
            self.append("assistant", result["content"])
        self.notify()

    def failed(self) -> None:
        self.busy = False
        self.append("notice", "The request did not finish. Check the task state before retrying.")
        self.notify()

    def reset(self) -> None:
        if self.busy or (
            self.result and self.result["status"] in {"waiting_input", "waiting_approval"}
        ):
            raise ValueError("Finish or cancel the current task before starting a new conversation")
        self.id = secrets.token_urlsafe(16)
        self.messages.clear()
        self.result = None
        self.task_id = None
        self.notify()

    async def snapshot(self, after: int = -1, wait: float = 0) -> dict[str, Any]:
        signal = self.changed
        if self.revision == after and wait:
            with suppress(TimeoutError):
                await asyncio.wait_for(signal.wait(), wait)
        return {
            "conversation_id": self.id,
            "stream_id": self.stream_id,
            "revision": self.revision,
            "messages": list(self.messages),
            "result": self.result,
            "busy": self.busy,
        }
