from pathlib import Path

import pytest

from edith.repository import RepositoryIndex
from edith.retrieval import HashingEmbedder


def test_repository_index_is_incremental_and_finds_symbols(tmp_path: Path) -> None:
    source = tmp_path / "service.py"
    source.write_text(
        "class Greeter:\n    def greet(self, name):\n        return f'Hello {name}'\n",
        encoding="utf-8",
    )
    index = RepositoryIndex(tmp_path / "index.sqlite", tmp_path)
    first = index.refresh()
    assert first.files_updated == 1
    assert first.symbols == 2
    assert index.find_symbols("greet")[0]["path"] == "service.py"
    assert index.search("Hello name")[0]["path"] == "service.py"
    second = index.refresh()
    assert second.files_updated == 0
    source.write_text("def goodbye(name):\n    return f'Bye {name}'\n", encoding="utf-8")
    third = index.refresh()
    assert third.files_updated == 1
    assert index.find_symbols("goodbye")
    source.unlink()
    removed = index.refresh()
    assert removed.files_removed == 1


def test_repository_database_cannot_cross_workspaces(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    database = tmp_path / "shared.sqlite"
    RepositoryIndex(database, first)
    with pytest.raises(ValueError, match="different workspace"):
        RepositoryIndex(database, second)


def test_repository_index_skips_sensitive_files(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("TOKEN=private", encoding="utf-8")
    (tmp_path / "safe.py").write_text("SAFE_VALUE = 1\n", encoding="utf-8")
    index = RepositoryIndex(tmp_path / "index.sqlite", tmp_path)
    index.refresh()
    assert index.search("private") == []
    assert index.search("SAFE_VALUE")


def test_repository_semantic_chunks_have_provenance_and_filter_secrets(tmp_path: Path) -> None:
    (tmp_path / "testing.md").write_text(
        "Run pytest after changing Python behavior.\n", encoding="utf-8"
    )
    (tmp_path / "unsafe.py").write_text(
        'api_key = "super-secret-value"\nprint("safe")\n', encoding="utf-8"
    )
    index = RepositoryIndex(tmp_path / "index.sqlite", tmp_path, HashingEmbedder())
    index.refresh()
    result = index.semantic_search("pytest Python tests")[0]
    assert result["path"] == "testing.md"
    assert result["sha256"]
    assert result["start_line"] == 1
    assert result["method"] == "semantic"
    results = index.search("super-secret-value")
    assert all("super-secret-value" not in result["excerpt"] for result in results)
    assert b"super-secret-value" not in (tmp_path / "index.sqlite").read_bytes()
    assert index.summary()["semantic_chunks"] == 1
