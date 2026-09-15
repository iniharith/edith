from pathlib import Path

from edith.contracts import StructuredToolResult
from edith.learning import LessonStore


class TestProtector:
    __test__ = False

    def protect(self, value: bytes, purpose: str) -> bytes:
        return purpose.encode() + b"\x00" + value[::-1]

    def unprotect(self, value: bytes, purpose: str) -> bytes:
        prefix, payload = value.split(b"\x00", 1)
        assert prefix.decode() == purpose
        return payload[::-1]


def outcome(name, arguments, *, code=0, status="observed", changed=None):
    return {
        "step": 1,
        **StructuredToolResult(
            tool=name,
            arguments=arguments,
            exit_code=code,
            stdout="private source contents",
            stderr="private error details",
            security_classification="safe",
            verification_status=status,
            changed_files=changed or [],
        ).model_dump(),
    }


def recovery():
    return [
        outcome("read_file", {"path": "missing.py"}, code=1, status="failed"),
        outcome("search_text", {"pattern": "calculate_postage", "glob": "**/*.py"}),
        outcome("read_file", {"path": "postage.py"}),
    ]


def test_verified_recovery_is_recalled_across_store_instances_and_scoped(tmp_path: Path):
    (tmp_path / "postage.py").write_text("def calculate_postage(): return 4\n")
    path = tmp_path / "lessons.db"
    store = LessonStore(path, TestProtector())
    lesson_id = store.record(
        tmp_path, "task-1", "Find calculate_postage", recovery(), verified=True
    )
    assert lesson_id
    reopened = LessonStore(path, TestProtector())
    recalled = reopened.search(tmp_path, "Explain calculate_postage")
    assert recalled[0]["kind"] == "recovered_failure"
    assert recalled[0]["source_task_id"] == "task-1"
    other = tmp_path / "other"
    other.mkdir()
    assert reopened.search(other, "calculate_postage") == []
    assert not reopened.delete(other, lesson_id)
    assert reopened.delete(tmp_path, lesson_id)
    assert reopened.list(tmp_path) == []


def test_no_learning_from_unverified_unresolved_or_unrelated_success(tmp_path: Path):
    store = LessonStore(tmp_path / "lessons.db", TestProtector())
    assert store.record(tmp_path, "a", "postage", recovery(), verified=False) is None
    assert store.record(tmp_path, "b", "postage", recovery()[:2], verified=True) is None
    assert store.record(tmp_path, "c", "postage", recovery()[:1], verified=True) is None
    assert store.list(tmp_path) == []


def test_write_learning_requires_latest_successful_checks(tmp_path: Path):
    store = LessonStore(tmp_path / "lessons.db", TestProtector())
    trace = [
        outcome("create_file", {"path": "a.py", "content": "private source"}, changed=["a.py"]),
        outcome("run_command", {"program": "python", "args": ["-m", "pytest"]}, status="passed"),
    ]
    assert store.record(tmp_path, "a", "create helper", trace, verified=True) is None
    trace.append(outcome("verify_changes", {"paths": ["a.py"]}, status="passed"))
    assert store.record(tmp_path, "b", "create helper", trace, verified=True)
    trace.insert(
        -1,
        outcome(
            "run_command", {"program": "python", "args": ["-m", "pytest"]}, status="failed", code=1
        ),
    )
    assert store.record(tmp_path, "c", "create helper", trace, verified=True) is None


def test_secrets_and_raw_tool_outputs_are_not_persisted(tmp_path: Path):
    store = LessonStore(tmp_path / "lessons.db", TestProtector())
    assert store.record(tmp_path, "a", "token=do-not-save", recovery(), verified=True) is None
    trace = recovery()
    trace[-1]["arguments"] = {"path": "password=private.txt"}
    assert store.record(tmp_path, "b", "postage", trace, verified=True) is None
    store.record(tmp_path, "c", "postage", recovery(), verified=True)
    lesson = store.list(tmp_path)[0]
    assert "private source contents" not in str(lesson)
    assert "private error details" not in str(lesson)
    assert lesson["training_eligible"] is False
    assert b"postage" not in store.database.read_bytes()


def test_changed_source_invalidates_retrieval(tmp_path: Path):
    source = tmp_path / "postage.py"
    source.write_text("original")
    store = LessonStore(tmp_path / "lessons.db", TestProtector())
    store.record(tmp_path, "a", "calculate_postage", recovery(), verified=True)
    assert store.search(tmp_path, "calculate_postage")
    source.write_text("changed")
    assert store.search(tmp_path, "calculate_postage") == []
    assert len(store.list(tmp_path)) == 1  # It remains reviewable and deletable.


def test_repeated_observations_are_deduplicated_and_capacity_is_bounded(tmp_path: Path):
    store = LessonStore(tmp_path / "lessons.db", TestProtector(), max_lessons=2)
    store.record(tmp_path, "a", "postage", recovery(), verified=True)
    store.record(tmp_path, "b", "postage", recovery(), verified=True)
    assert len(store.list(tmp_path)) == 1
    assert store.list(tmp_path)[0]["observations"] == 2
    for goal in ("receipt", "invoice"):
        store.record(tmp_path, goal, goal, recovery(), verified=True)
    assert len(store.list(tmp_path)) == 2


def test_paths_outside_workspace_and_ephemeral_desktop_targets_are_rejected(tmp_path: Path):
    store = LessonStore(tmp_path / "lessons.db", TestProtector())
    trace = recovery()
    trace[-1]["arguments"] = {"path": "../outside.py"}
    assert store.record(tmp_path, "a", "postage", trace, verified=True) is None
    trace = [outcome("desktop_windows", {}), outcome("desktop_click", {"window_id": "w-1"})]
    assert store.record(tmp_path, "b", "click", trace, verified=True) is None
