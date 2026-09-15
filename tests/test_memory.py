from pathlib import Path

from edith.memory import MemoryStore


def test_memory_is_workspace_scoped_and_rejects_secrets(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.db")
    workspace_a = tmp_path / "a"
    workspace_b = tmp_path / "b"
    assert store.add(workspace_a, "Fix parser behavior", "Parser tests now pass")
    assert store.search(workspace_a, "parser")
    assert store.search(workspace_b, "parser") == []
    assert not store.add(workspace_a, "api_key=do-not-store", "secret")
