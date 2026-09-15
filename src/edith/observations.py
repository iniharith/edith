"""Optional, default-off observation compression with bound originals retention.

Large unstructured tool observations can be compressed (headroom-ai, optional) so
the local model sees a smaller prompt.  The controller keeps the full original
result object for verification and grading, and originals are retained in a
bounded, task-scoped store so an exact copy can be recovered by key.
"""

from __future__ import annotations

import asyncio
import importlib
import secrets
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


class ObservationStore:
    """Bounded, task-scoped retention of original observation text.

    Keys are random, so the store never exposes file paths or content positions.
    Entries are evicted per task (LRU) and across tasks (global char budget).
    """

    def __init__(
        self,
        max_entries_per_task: int = 24,
        max_chars_per_task: int = 4_000_000,
        max_chars_global: int = 16_000_000,
    ) -> None:
        if min(max_entries_per_task, max_chars_per_task, max_chars_global) <= 0:
            raise ValueError("Observation store bounds must be positive")
        self.max_entries_per_task = max_entries_per_task
        self.max_chars_per_task = max_chars_per_task
        self.max_chars_global = max_chars_global
        self._tasks: dict[str, OrderedDict[str, str]] = {}
        self._chars: dict[str, int] = {}

    def _evict_oldest(self, task_id: str) -> None:
        entries = self._tasks[task_id]
        chars = self._chars[task_id]
        while len(entries) > self.max_entries_per_task:
            _, text = entries.popitem(last=False)
            chars -= len(text)
        while chars > self.max_chars_per_task:
            _, text = entries.popitem(last=False)
            chars -= len(text)
        self._chars[task_id] = max(0, chars)

    def _evict_globally(self) -> None:
        while sum(self._chars.values()) > self.max_chars_global:
            chosen = min(self._chars, key=lambda task_id: task_id)
            entries = self._tasks[chosen]
            if not entries:
                del self._tasks[chosen]
                del self._chars[chosen]
                continue
            _, text = entries.popitem(last=False)
            self._chars[chosen] = max(0, self._chars[chosen] - len(text))

    def put(self, task_id: str, key: str, text: str) -> bool:
        if len(text) > self.max_chars_per_task:
            return False
        entries = self._tasks.setdefault(task_id, OrderedDict())
        self._chars.setdefault(task_id, 0)
        entries[key] = text
        self._chars[task_id] += len(text)
        self._evict_oldest(task_id)
        self._evict_globally()
        return True

    def get(self, task_id: str, key: str) -> str | None:
        entries = self._tasks.get(task_id)
        if not entries:
            return None
        text = entries.get(key)
        if text is None:
            return None
        entries.move_to_end(key)
        return text

    def clear(self, task_id: str) -> None:
        self._tasks.pop(task_id, None)
        self._chars.pop(task_id, None)

    def stats(self) -> dict[str, Any]:
        return {
            "tasks": len(self._tasks),
            "entries": sum(len(entries) for entries in self._tasks.values()),
            "chars": sum(self._chars.values()),
        }


class _Compressor(Protocol):
    """Engine contract: return None, a str, or an object with `compressed`."""

    def __call__(self, text: str) -> Any: ...


def _extract(result: Any) -> str | None:
    value = getattr(result, "compressed", None)
    if value is None:
        value = result
    if not isinstance(value, str) or not value:
        return None
    return value


@dataclass(slots=True)
class ObservationCompressor:
    """Async-safe, silent-fallback text compressor for model-facing observations.

    `engine` is injected for tests; the production path lazily imports headroom-ai
    and runs it in a worker thread.  Any failure returns the original untouched.
    Only observations that fit the bounded store are compressed.
    """

    enabled: bool = False
    min_chars: int = 6_000
    store: ObservationStore = field(default_factory=ObservationStore)
    engine: _Compressor | None = None
    _headroom: Callable[[str], Any] | None = None

    def __post_init__(self) -> None:
        if self.min_chars < 0:
            raise ValueError("min_chars must not be negative")

    def _load_headroom(self) -> Callable[[str], Any]:
        if self._headroom is None:
            module = importlib.import_module("headroom.compression")
            config_class = module.UniversalCompressorConfig
            compressor = module.UniversalCompressor(
                config_class(
                    use_magika=False,
                    use_kompress=False,
                    use_entropy_preservation=False,
                    ccr_enabled=False,
                    min_content_length=256,
                )
            )
            self._headroom = compressor.compress
        return self._headroom

    def _compress_text(self, text: str) -> str | None:
        try:
            engine = self.engine or self._load_headroom()
            result = engine(text)
        except Exception:
            return None
        compressed = _extract(result)
        if compressed is None:
            return None
        if len(compressed) >= len(text) * 0.75:
            return None
        return compressed

    async def compress(self, task_id: str, text: str) -> str:
        """Return a bounded model-facing representation of one observation."""
        if not self.enabled or len(text) < self.min_chars:
            return text
        compressed = await asyncio.to_thread(self._compress_text, text)
        if compressed is None or len(compressed) >= len(text) * 0.75:
            return text
        key = secrets.token_hex(8)
        if not self.store.put(task_id, key, text):
            return text
        return (
            f"<observations_compressed key={key} original_chars={len(text)} "
            f"compressed_chars={len(compressed)}>"
            f"{compressed}</observations_compressed>"
        )

    def retrieve(self, task_id: str, key: str) -> str | None:
        return self.store.get(task_id, key)
