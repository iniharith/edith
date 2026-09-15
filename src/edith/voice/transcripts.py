from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from edith.security import contains_secret
from edith.voice.contracts import Transcript


class TranscriptStore:
    def __init__(self, database: Path) -> None:
        database.parent.mkdir(parents=True, exist_ok=True)
        self.database = database
        self._lock = threading.Lock()
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS voice_transcripts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    text TEXT NOT NULL,
                    language TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    task_id TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def add(self, workspace: Path, transcript: Transcript, task_id: str | None) -> bool:
        if contains_secret(transcript.text):
            return False
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO voice_transcripts(workspace, text, language, confidence, task_id, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    str(workspace),
                    transcript.text,
                    transcript.language,
                    transcript.confidence,
                    task_id,
                    datetime.now(UTC).isoformat(),
                ),
            )
        return True

    def list(self, workspace: Path, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT id, text, language, confidence, task_id, created_at "
                "FROM voice_transcripts WHERE workspace = ? ORDER BY id DESC LIMIT ?",
                (str(workspace), max(1, min(limit, 1_000))),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete(self, workspace: Path, transcript_id: int | None = None) -> int:
        with self._lock, self._connect() as connection:
            if transcript_id is None:
                cursor = connection.execute(
                    "DELETE FROM voice_transcripts WHERE workspace = ?", (str(workspace),)
                )
            else:
                cursor = connection.execute(
                    "DELETE FROM voice_transcripts WHERE workspace = ? AND id = ?",
                    (str(workspace), transcript_id),
                )
            return int(cursor.rowcount)

    def export(self, workspace: Path, path: Path) -> int:
        records = self.list(workspace, 1_000)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )
        return len(records)
