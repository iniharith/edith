from __future__ import annotations

import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from edith.security import contains_secret


class MemoryStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    user_text TEXT NOT NULL,
                    assistant_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _safe(text: str) -> bool:
        return not contains_secret(text)

    @staticmethod
    def _workspace(workspace: Path) -> str:
        return str(workspace.expanduser().resolve())

    def add(self, workspace: Path, user_text: str, assistant_text: str) -> bool:
        if not self._safe(user_text) or not self._safe(assistant_text):
            return False
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO interactions(workspace, user_text, assistant_text, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    self._workspace(workspace),
                    user_text[:20_000],
                    assistant_text[:20_000],
                    datetime.now(UTC).isoformat(),
                ),
            )
        return True

    def search(self, workspace: Path, query: str, limit: int = 4) -> list[str]:
        words = {word.lower() for word in re.findall(r"[A-Za-z0-9_]{3,}", query)}
        if not words:
            return []
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT user_text, assistant_text
                FROM interactions
                WHERE workspace = ?
                ORDER BY id DESC LIMIT 200
                """,
                (self._workspace(workspace),),
            ).fetchall()
        scored: list[tuple[int, str]] = []
        for row in rows:
            text = f"User: {row['user_text']}\nEDITH: {row['assistant_text']}"
            haystack = text.lower()
            score = sum(1 for word in words if word in haystack)
            if score:
                scored.append((score, text))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [text for _, text in scored[:limit]]
