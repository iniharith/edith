from __future__ import annotations

import builtins
import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from edith.retrieval.embedding import Embedder, cosine, pack_vector, unpack_vector
from edith.security import contains_secret


class Protector(Protocol):
    def protect(self, value: bytes, purpose: str) -> bytes: ...
    def unprotect(self, value: bytes, purpose: str) -> bytes: ...


@dataclass(frozen=True, slots=True)
class PersonalMemory:
    id: str
    text: str
    kind: str
    scope: str
    workspace: str | None
    source: str
    created_at: str
    updated_at: str
    revision: int
    supersedes_id: str | None
    status: str
    training_eligible: bool = False


class PersonalMemoryStore:
    def __init__(self, database: Path, protector: Protector, embedder: Embedder) -> None:
        database.parent.mkdir(parents=True, exist_ok=True)
        self.database = database
        self.protector = protector
        self.embedder = embedder
        self._lock = threading.Lock()
        with self._connect() as connection:
            connection.executescript(
                """
                PRAGMA secure_delete = ON;
                CREATE TABLE IF NOT EXISTS personal_memories (
                    id TEXT PRIMARY KEY,
                    ciphertext BLOB NOT NULL,
                    embedding BLOB NOT NULL,
                    kind TEXT NOT NULL,
                    scope TEXT NOT NULL CHECK(scope IN ('global', 'workspace')),
                    workspace TEXT,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    supersedes_id TEXT,
                    status TEXT NOT NULL CHECK(status IN ('active', 'superseded')),
                    model_id TEXT NOT NULL,
                    dimension INTEGER NOT NULL,
                    training_eligible INTEGER NOT NULL DEFAULT 0 CHECK(training_eligible = 0)
                );
                CREATE INDEX IF NOT EXISTS personal_scope
                ON personal_memories(status, scope, workspace);
                PRAGMA user_version = 1;
                """
            )
            stale = connection.execute(
                "SELECT id, ciphertext FROM personal_memories "
                "WHERE model_id != ? OR dimension != ?",
                (self.embedder.model_id, self.embedder.dimension),
            ).fetchall()
            for row in stale:
                text = self.protector.unprotect(
                    row["ciphertext"], f"personal:{row['id']}:text"
                ).decode("utf-8")
                vector = pack_vector(self.embedder.embed([text])[0])
                encrypted = self.protector.protect(vector, f"personal:{row['id']}:vector")
                connection.execute(
                    "UPDATE personal_memories SET embedding = ?, model_id = ?, dimension = ? "
                    "WHERE id = ?",
                    (encrypted, self.embedder.model_id, self.embedder.dimension, row["id"]),
                )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA secure_delete = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _canonical_workspace(workspace: Path | None) -> str | None:
        return str(workspace.resolve(strict=True)) if workspace else None

    def _decode(self, row: sqlite3.Row) -> PersonalMemory:
        text = self.protector.unprotect(row["ciphertext"], f"personal:{row['id']}:text").decode(
            "utf-8"
        )
        return PersonalMemory(
            id=row["id"],
            text=text,
            kind=row["kind"],
            scope=row["scope"],
            workspace=row["workspace"],
            source=row["source"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            revision=row["revision"],
            supersedes_id=row["supersedes_id"],
            status=row["status"],
            training_eligible=False,
        )

    def add(
        self,
        text: str,
        kind: str = "preference",
        scope: str = "global",
        workspace: Path | None = None,
        source: str = "explicit_user",
        revision: int = 1,
        supersedes_id: str | None = None,
    ) -> PersonalMemory:
        text = text.strip()
        if not text:
            raise ValueError("Personal memory cannot be empty")
        if contains_secret(text):
            raise ValueError("Personal memory cannot contain a detected secret")
        if scope not in {"global", "workspace"}:
            raise ValueError("Personal memory scope must be global or workspace")
        canonical = self._canonical_workspace(workspace)
        if scope == "workspace" and canonical is None:
            raise ValueError("Workspace-scoped memory requires an existing workspace")
        if scope == "global" and canonical is not None:
            raise ValueError("Global memory cannot specify a workspace")
        memory_id = str(uuid.uuid4())
        now = datetime.now(UTC).isoformat()
        vector = pack_vector(self.embedder.embed([text])[0])
        ciphertext = self.protector.protect(text.encode("utf-8"), f"personal:{memory_id}:text")
        encrypted_vector = self.protector.protect(vector, f"personal:{memory_id}:vector")
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO personal_memories(id, ciphertext, embedding, kind, scope, "
                "workspace, source, created_at, updated_at, revision, supersedes_id, status, "
                "model_id, dimension, training_eligible) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, 0)",
                (
                    memory_id,
                    ciphertext,
                    encrypted_vector,
                    kind,
                    scope,
                    canonical,
                    source,
                    now,
                    now,
                    revision,
                    supersedes_id,
                    self.embedder.model_id,
                    self.embedder.dimension,
                ),
            )
            row = connection.execute(
                "SELECT * FROM personal_memories WHERE id = ?", (memory_id,)
            ).fetchone()
        return self._decode(row)

    def list(
        self, workspace: Path | None = None, include_superseded: bool = False
    ) -> list[PersonalMemory]:
        canonical = self._canonical_workspace(workspace)
        status_clause = "" if include_superseded else "AND status = 'active'"
        with self._lock, self._connect() as connection:
            if canonical is None:
                rows = connection.execute(
                    f"SELECT * FROM personal_memories WHERE scope = 'global' {status_clause} "
                    "ORDER BY created_at DESC"
                ).fetchall()
            else:
                rows = connection.execute(
                    f"SELECT * FROM personal_memories WHERE "
                    f"(scope = 'global' OR workspace = ?) {status_clause} ORDER BY created_at DESC",
                    (canonical,),
                ).fetchall()
        return [self._decode(row) for row in rows]

    def correct(self, memory_id: str, text: str) -> PersonalMemory:
        text = text.strip()
        if not text:
            raise ValueError("Personal memory cannot be empty")
        if contains_secret(text):
            raise ValueError("Personal memory cannot contain a detected secret")
        replacement_id = str(uuid.uuid4())
        now = datetime.now(UTC).isoformat()
        vector = pack_vector(self.embedder.embed([text])[0])
        ciphertext = self.protector.protect(text.encode("utf-8"), f"personal:{replacement_id}:text")
        encrypted_vector = self.protector.protect(vector, f"personal:{replacement_id}:vector")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM personal_memories WHERE id = ? AND status = 'active'", (memory_id,)
            ).fetchone()
            if row is None:
                raise KeyError("Active personal memory was not found")
            current = self._decode(row)
            connection.execute(
                "INSERT INTO personal_memories(id, ciphertext, embedding, kind, scope, "
                "workspace, source, created_at, updated_at, revision, supersedes_id, status, "
                "model_id, dimension, training_eligible) "
                "VALUES (?, ?, ?, ?, ?, ?, 'explicit_correction', ?, ?, ?, ?, 'active', ?, ?, 0)",
                (
                    replacement_id,
                    ciphertext,
                    encrypted_vector,
                    current.kind,
                    current.scope,
                    current.workspace,
                    now,
                    now,
                    current.revision + 1,
                    current.id,
                    self.embedder.model_id,
                    self.embedder.dimension,
                ),
            )
            connection.execute(
                "UPDATE personal_memories SET status = 'superseded', updated_at = ? WHERE id = ?",
                (now, memory_id),
            )
            replacement = connection.execute(
                "SELECT * FROM personal_memories WHERE id = ?", (replacement_id,)
            ).fetchone()
        return self._decode(replacement)

    def search(
        self, workspace: Path, query: str, limit: int = 4, minimum_score: float = 0.15
    ) -> builtins.list[dict[str, Any]]:
        query_vector = self.embedder.embed([query])[0]
        canonical = self._canonical_workspace(workspace)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM personal_memories WHERE status = 'active' AND "
                "(scope = 'global' OR workspace = ?) AND model_id = ? AND dimension = ?",
                (canonical, self.embedder.model_id, self.embedder.dimension),
            ).fetchall()
        ranked = []
        for row in rows:
            encrypted = self.protector.unprotect(row["embedding"], f"personal:{row['id']}:vector")
            score = cosine(query_vector, unpack_vector(encrypted, row["dimension"]))
            memory = self._decode(row)
            if score >= minimum_score and not contains_secret(memory.text):
                ranked.append({**asdict(memory), "score": score, "method": "semantic"})
        ranked.sort(key=lambda item: float(item["score"]), reverse=True)
        return ranked[: max(1, min(limit, 20))]

    def delete(self, memory_id: str | None = None) -> int:
        with self._lock, self._connect() as connection:
            if memory_id is None:
                cursor = connection.execute("DELETE FROM personal_memories")
            else:
                cursor = connection.execute(
                    "DELETE FROM personal_memories WHERE id = ?", (memory_id,)
                )
            return int(cursor.rowcount)

    def export(self, path: Path, workspace: Path | None = None) -> int:
        memories = self.list(workspace, include_superseded=True)
        if any(contains_secret(memory.text) for memory in memories):
            raise ValueError("Personal memory export was blocked by the current secret policy")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "".join(json.dumps(asdict(memory), ensure_ascii=False) + "\n" for memory in memories),
            encoding="utf-8",
        )
        return len(memories)
