"""Bounded, process-local activity notifications for paired displays."""

from __future__ import annotations

import asyncio
from collections import deque
from contextlib import suppress
from typing import Any


class DisplayActivity:
    def __init__(self) -> None:
        self.events: deque[dict[str, Any]] = deque(maxlen=128)
        self.revision = 0
        self.changed = asyncio.Event()

    def publish(self, status: str, task_id: str = "", steps: int = 0) -> None:
        self.revision += 1
        self.events.append(
            {"revision": self.revision, "status": status, "task_id": task_id, "steps": steps}
        )
        self.changed.set()
        self.changed = asyncio.Event()

    async def read(self, after: int, wait: float = 20) -> dict[str, Any]:
        # Capture the event before awaiting, so publication cannot be missed.
        signal = self.changed
        if after == self.revision and wait:
            with suppress(TimeoutError):
                await asyncio.wait_for(signal.wait(), timeout=wait)
        reset = after > self.revision or (
            bool(self.events) and after < self.events[0]["revision"] - 1
        )
        return {
            "revision": self.revision,
            "reset": reset,
            "events": [event for event in self.events if reset or event["revision"] > after],
        }
