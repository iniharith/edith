import os
from pathlib import Path

import pytest

from edith.tools import ToolError, WorkspaceTools


def test_intentional_adjacent_duplication_is_allowed(tmp_path: Path) -> None:
    target = tmp_path / "sample.txt"
    target.write_text("hello!", encoding="utf-8")
    WorkspaceTools(tmp_path).replace_text("sample.txt", "hello", "hello!")
    assert target.read_text(encoding="utf-8") == "hello!!"


def test_file_tools_stay_in_workspace(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    assert tools.create_directory("src").startswith("Created directory")
    assert tools.create_file("src/app.py", "print('hello')\n").startswith("Created")
    assert tools.create_file("hello.py", "print('hello')\n").startswith("Created")
    assert "1: print('hello')" in tools.read_file("hello.py")
    assert "hello.py:1" in tools.search_text("hello")
    assert tools.replace_text("hello.py", "hello", "hai").startswith("Updated")
    assert "hai" in tools.read_file("hello.py")


def test_replace_text_rejects_no_op_without_writing(tmp_path: Path) -> None:
    target = tmp_path / "module.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)

    with pytest.raises(ToolError, match="must change"):
        tools.replace_text("module.py", "VALUE", "VALUE")

    assert target.read_text(encoding="utf-8") == "VALUE = 1\n"


def test_replace_text_rejects_duplicate_adjacent_suffix(tmp_path: Path) -> None:
    target = tmp_path / "module.py"
    target.write_text("def build():\n    pass\n", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)

    with pytest.raises(ToolError, match="Python invalid"):
        tools.replace_text("module.py", "def build()", "def build():")

    assert target.read_text(encoding="utf-8") == "def build():\n    pass\n"


def test_replace_text_rejects_invalid_python_without_writing(tmp_path: Path) -> None:
    target = tmp_path / "module.py"
    target.write_text("def build():\n    pass\n", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)

    with pytest.raises(ToolError, match="Python invalid"):
        tools.replace_text("module.py", "pass", "return value(")

    assert target.read_text(encoding="utf-8") == "def build():\n    pass\n"


def test_path_traversal_is_blocked(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    with pytest.raises(ToolError, match="escapes"):
        tools.read_file("../outside.txt")
    with pytest.raises(ToolError, match="escapes"):
        tools.create_file("../outside.txt", "no")


def test_symlink_read_is_blocked(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-secret.txt"
    outside.write_text("secret material", encoding="utf-8")
    link = tmp_path / "linked.txt"
    try:
        os.symlink(outside, link)
    except OSError:
        pytest.skip("Windows symlink permission is unavailable")
    tools = WorkspaceTools(tmp_path)
    with pytest.raises(ToolError, match="escapes"):
        tools.read_file("linked.txt")
    assert "linked.txt" not in tools.list_files()


def test_sensitive_files_are_not_read_or_listed(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("TOKEN=private", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)
    assert ".env" not in tools.list_files()
    with pytest.raises(ToolError, match="Sensitive"):
        tools.read_file(".env")


@pytest.mark.asyncio
async def test_command_policy_blocks_shell_and_installs(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    with pytest.raises(ToolError, match="allowlisted"):
        await tools.run_command("powershell", ["-Command", "Get-ChildItem"])
    with pytest.raises(ToolError, match="manual approval"):
        await tools.run_command("npm", ["install"])
    with pytest.raises(ToolError, match="Inline Python"):
        await tools.run_command("python", ["-c", "print('unsafe')"])
    with pytest.raises(ToolError, match="Inline Node"):
        await tools.run_command("node", ["--eval", "console.log('unsafe')"])


@pytest.mark.asyncio
async def test_git_branch_creation_is_blocked(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    with pytest.raises(ToolError, match="limited"):
        await tools.git_inspect(["branch", "new-branch"])
