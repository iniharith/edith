from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from edith.memory import PersonalMemoryStore
from edith.retrieval import HashingEmbedder


class TestProtector:
    def protect(self, value: bytes, purpose: str) -> bytes:
        return b"encrypted:" + purpose.encode() + b":" + value[::-1]

    def unprotect(self, value: bytes, purpose: str) -> bytes:
        prefix = b"encrypted:" + purpose.encode() + b":"
        if not value.startswith(prefix):
            raise ValueError("wrong encryption purpose")
        return value[len(prefix) :][::-1]


def test_personal_memory_is_encrypted_scoped_and_excluded_from_training(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    database = tmp_path / "personal.db"
    store = PersonalMemoryStore(database, TestProtector(), HashingEmbedder())
    global_memory = store.add("I prefer pytest for Python", scope="global")
    scoped_memory = store.add("Use pnpm in this project", scope="workspace", workspace=first)

    raw = database.read_bytes()
    assert b"I prefer pytest" not in raw
    assert b"Use pnpm" not in raw
    assert not global_memory.training_eligible
    assert {memory.id for memory in store.list(first)} == {global_memory.id, scoped_memory.id}
    assert [memory.id for memory in store.list(second)] == [global_memory.id]
    assert store.search(first, "pytest Python")[0]["id"] == global_memory.id
    with sqlite3.connect(database) as connection:
        assert (
            connection.execute("SELECT MAX(training_eligible) FROM personal_memories").fetchone()[0]
            == 0
        )


def test_personal_memory_correction_export_deletion_and_secret_rejection(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    store = PersonalMemoryStore(tmp_path / "personal.db", TestProtector(), HashingEmbedder())
    original = store.add("Prefer tabs", scope="workspace", workspace=workspace)
    corrected = store.correct(original.id, "Prefer four spaces")
    active = store.list(workspace)
    assert [memory.id for memory in active] == [corrected.id]
    assert corrected.supersedes_id == original.id
    assert corrected.revision == 2
    history = store.list(workspace, include_superseded=True)
    assert {memory.status for memory in history} == {"active", "superseded"}
    output = workspace / "memory.jsonl"
    assert store.export(output, workspace) == 2
    assert "Prefer four spaces" in output.read_text(encoding="utf-8")
    assert store.delete(corrected.id) == 1
    with pytest.raises(ValueError, match="secret"):
        store.add("api_key=super-secret-value")


def test_personal_vectors_are_rebuilt_when_embedding_model_changes(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    database = tmp_path / "personal.db"
    protector = TestProtector()
    original_store = PersonalMemoryStore(database, protector, HashingEmbedder(64))
    memory = original_store.add("Prefer bilingual explanations")
    replacement_store = PersonalMemoryStore(database, protector, HashingEmbedder(128))
    assert replacement_store.search(workspace, "bilingual explanations")[0]["id"] == memory.id
    with sqlite3.connect(database) as connection:
        model_id, dimension = connection.execute(
            "SELECT model_id, dimension FROM personal_memories WHERE id = ?", (memory.id,)
        ).fetchone()
    assert model_id == "blake2b-hashing-v1-128"
    assert dimension == 128
