import hashlib
from pathlib import Path

import pytest

from edith.repository import RepositoryIndex
from edith.tools import ToolError, WorkspaceTools


def test_hash_guarded_patch_and_repository_tools(tmp_path: Path) -> None:
    source = tmp_path / "maths.py"
    source.write_text("def add(a, b):\n    return 0\n", encoding="utf-8")
    index = RepositoryIndex(tmp_path / "index.sqlite", tmp_path)
    tools = WorkspaceTools(tmp_path, repository_index=index)
    mapped = tools.map_repository()
    assert "maths.py" in tools.retrieve_context("return")
    assert "add" in tools.find_symbols("add")
    assert "files_indexed" in mapped
    digest = tools.file_sha256("maths.py")
    result = tools.apply_patch(
        "maths.py",
        digest,
        [{"old": "    return 0", "new": "    return a + b"}],
    )
    assert "after_sha256" in result
    assert "return a + b" in source.read_text(encoding="utf-8")
    verification = tools.verify_changes(["maths.py"])
    current = hashlib.sha256(source.read_bytes()).hexdigest()
    assert current in verification


def test_patch_rejects_stale_hash_and_ambiguous_replacement(tmp_path: Path) -> None:
    source = tmp_path / "value.py"
    source.write_text("VALUE = 1\nVALUE = 1\n", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)
    stale = "0" * 64
    with pytest.raises(ToolError, match="changed after inspection"):
        tools.apply_patch("value.py", stale, [{"old": "1", "new": "2"}])
    digest = tools.file_sha256("value.py")
    with pytest.raises(ToolError, match="found 2"):
        tools.apply_patch("value.py", digest, [{"old": "VALUE = 1", "new": "VALUE = 2"}])
