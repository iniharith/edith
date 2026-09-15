"""Bounded, workspace-scoped procedural memory from observed tool outcomes.

Lessons are retrieval data, never executable permissions or automatic training data.
No model, embedding service, or background worker is needed to maintain this store.
"""

from __future__ import annotations

import builtins
import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from edith.contracts import StructuredToolResult
from edith.memory.personal import Protector
from edith.security import contains_secret

_ARGUMENTS = {"path", "paths", "pattern", "glob", "program", "cwd", "args", "symbol", "query"}
_MUTATIONS = {"create_file", "create_directory", "replace_text", "apply_patch"}
_STOP_WORDS = {"the", "and", "this", "that", "with", "please", "fail", "file", "dalam"}
_SENSITIVE_FLAGS = re.compile(r"(?i)--(?:password|token|api-key|secret)|authorization")


class LessonStore:
    def __init__(self, database: Path, protector: Protector, max_lessons: int = 100) -> None:
        if not 1 <= max_lessons <= 1000:
            raise ValueError("Lesson limit must be between 1 and 1000")
        database.parent.mkdir(parents=True, exist_ok=True)
        self.database = database
        self.protector = protector
        self.max_lessons = max_lessons
        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS lessons ("
                "id TEXT PRIMARY KEY, workspace TEXT NOT NULL, ciphertext BLOB NOT NULL, "
                "updated_at TEXT NOT NULL, expires_at TEXT NOT NULL, uses INTEGER NOT NULL)"
            )
            db.execute("CREATE INDEX IF NOT EXISTS lesson_scope ON lessons(workspace)")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _scope(workspace: Path) -> str:
        return str(workspace.resolve(strict=True))

    @staticmethod
    def _digest(path: Path) -> str:
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()

    def record(
        self,
        workspace: Path,
        task_id: str,
        goal: str,
        trace: list[dict[str, Any]],
        *,
        verified: bool,
    ) -> str | None:
        if not verified or not 2 <= len(trace) <= 100 or contains_secret(goal):
            return None
        results = [
            StructuredToolResult.model_validate(
                {key: value for key, value in row.items() if key != "step"}
            )
            for row in trace
        ]
        if results[-1].exit_code != 0:
            return None
        successes = [row for row in results if row.exit_code == 0]
        failures = [row for row in results if row.exit_code != 0]
        if not successes or (not failures and len(successes) < 2):
            return None
        # A recovered failure must have a later successful call to that same tool.
        recovered = any(
            failed.exit_code != 0
            and any(
                later.exit_code == 0 and later.tool == failed.tool for later in results[i + 1 :]
            )
            for i, failed in enumerate(results)
        )
        if failures and not recovered:
            return None
        mutation_positions = [
            i for i, row in enumerate(results) if row.changed_files or row.tool in _MUTATIONS
        ]
        if mutation_positions:
            later = results[mutation_positions[-1] + 1 :]
            for name in ("run_command", "verify_changes"):
                checks = [row for row in later if row.tool == name]
                if (
                    not checks
                    or checks[-1].exit_code != 0
                    or checks[-1].verification_status != "passed"
                ):
                    return None

        root = workspace.resolve(strict=True)
        steps: list[dict[str, Any]] = []
        dependencies: dict[str, str] = {}
        for row in results:
            # Browser/desktop sessions are ephemeral and must never be replayed as skills.
            if row.tool.startswith(("browser_", "desktop_")):
                return None
            arguments = {key: value for key, value in row.arguments.items() if key in _ARGUMENTS}
            serialized = json.dumps(arguments, ensure_ascii=False)
            if (
                len(serialized) > 1500
                or contains_secret(serialized)
                or _SENSITIVE_FLAGS.search(serialized)
            ):
                return None
            steps.append(
                {
                    "tool": row.tool,
                    "arguments": arguments,
                    "outcome": "failed" if row.exit_code else "succeeded",
                }
            )
            candidate = arguments.get("path")
            if isinstance(candidate, str):
                resolved = (root / candidate).resolve()
                if not resolved.is_relative_to(root):
                    return None
                if resolved.is_file():
                    if resolved.stat().st_size > 2_000_000:
                        return None
                    dependencies[candidate] = self._digest(resolved)
        lesson: dict[str, Any] = {
            "goal": goal[:300],
            "steps": steps[-12:],
            "dependencies": dependencies,
            "kind": "recovered_failure" if recovered else "verified_workflow",
            "source_task_id": task_id,
            "training_eligible": False,
            "note": "Past observations only. Recheck files and permissions before reuse.",
        }
        identity = json.dumps({"goal": lesson["goal"], "steps": lesson["steps"]}, sort_keys=True)
        scope = self._scope(workspace)
        lesson_id = hashlib.sha256((scope + identity).encode()).hexdigest()[:32]
        payload = json.dumps(lesson, ensure_ascii=False).encode()
        encrypted = self.protector.protect(payload, f"lesson:{lesson_id}")
        now = datetime.now(UTC)
        with self._connect() as db:
            db.execute(
                "INSERT INTO lessons VALUES (?, ?, ?, ?, ?, 1) ON CONFLICT(id) DO UPDATE SET "
                "ciphertext=excluded.ciphertext, updated_at=excluded.updated_at, "
                "expires_at=excluded.expires_at, uses=lessons.uses+1",
                (
                    lesson_id,
                    scope,
                    encrypted,
                    now.isoformat(),
                    (now + timedelta(days=30)).isoformat(),
                ),
            )
            db.execute("DELETE FROM lessons WHERE expires_at < ?", (now.isoformat(),))
            db.execute(
                "DELETE FROM lessons WHERE workspace=? AND id NOT IN ("
                "SELECT id FROM lessons WHERE workspace=? ORDER BY updated_at DESC LIMIT ?)",
                (scope, scope, self.max_lessons),
            )
        return lesson_id

    def list(self, workspace: Path) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM lessons WHERE workspace=? AND expires_at>=? "
                "ORDER BY updated_at DESC LIMIT ?",
                (self._scope(workspace), datetime.now(UTC).isoformat(), self.max_lessons),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            value = json.loads(self.protector.unprotect(row["ciphertext"], f"lesson:{row['id']}"))
            value.update(id=row["id"], updated_at=row["updated_at"], observations=row["uses"])
            items.append(value)
        return items

    def search(self, workspace: Path, query: str, limit: int = 3) -> builtins.list[dict[str, Any]]:
        if not 1 <= limit <= 3:
            raise ValueError("At most three lessons may be recalled")
        words = set(re.findall(r"[\w]{3,}", query.lower())) - _STOP_WORDS
        root = workspace.resolve(strict=True)
        scored: builtins.list[tuple[int, dict[str, Any]]] = []
        for lesson in self.list(workspace):
            try:
                stale = False
                for relative, expected in lesson["dependencies"].items():
                    target = (root / relative).resolve(strict=True)
                    if (
                        not target.is_relative_to(root)
                        or not target.is_file()
                        or target.stat().st_size > 2_000_000
                        or self._digest(target) != expected
                    ):
                        stale = True
                        break
                if stale:
                    continue
            except OSError:
                continue
            haystack = json.dumps(lesson, ensure_ascii=False).lower()
            score = sum(word in haystack for word in words)
            if score:
                # Bounded context; full evidence remains available in the local review list.
                item = {
                    key: lesson[key] for key in ("id", "goal", "kind", "note", "source_task_id")
                }
                item["steps"] = lesson["steps"][-6:]
                if len(json.dumps(item, ensure_ascii=False)) <= 2400:
                    scored.append((score, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [lesson for _, lesson in scored[:limit]]

    def delete(self, workspace: Path, lesson_id: str) -> bool:
        with self._connect() as db:
            result = db.execute(
                "DELETE FROM lessons WHERE workspace=? AND id=?",
                (self._scope(workspace), lesson_id),
            )
        return result.rowcount == 1
