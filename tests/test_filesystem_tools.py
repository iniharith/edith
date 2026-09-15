from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from edith.contracts import TaskContract
from edith.security import ApprovalManager, PolicyEngine
from edith.security.fsguard import is_protected_target, is_within_roots
from edith.security.recycle import recycle_to_bin
from edith.tools import ToolBroker, ToolError, WorkspaceTools


@pytest.fixture
def tools(tmp_path: Path) -> WorkspaceTools:
    return WorkspaceTools(tmp_path)


def _absolute_text_file(directory: Path, name: str = "outside.txt") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text("outside content\nsecond line\n", encoding="utf-8")
    return path


def _contract(tmp_path: Path, allowed: set[str]) -> TaskContract:
    return TaskContract(
        goal="filesystem tools",
        approved_roots=[tmp_path],
        allowed_tools=allowed,
        requires_confirmation=set(),
    )


def test_protected_system_path_is_rejected(tmp_path: Path) -> None:
    system_root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    assert is_protected_target(system_root)
    assert is_protected_target(system_root / "System32")
    assert is_protected_target(system_root / "system32" / "win.ini")
    assert is_protected_target(Path(system_root.anchor))


def test_cannot_create_inside_protected_system_root(tmp_path: Path) -> None:
    system_root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    with pytest.raises(ToolError, match="protected Windows system location"):
        WorkspaceTools(tmp_path).create_directory(str(system_root / "edith-guard-test-unique"))


def test_absolute_read_outside_workspace(tools: WorkspaceTools, tmp_path: Path) -> None:
    outside = _absolute_text_file(tmp_path.parent / "outside-absolute")
    result = tools.read_file(str(outside))
    assert "outside content" in result


def test_workspace_relative_read_still_works(tools: WorkspaceTools, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    assert "hello" in tools.read_file("a.txt")


def test_path_escape_relative_still_blocked(tools: WorkspaceTools) -> None:
    with pytest.raises(ToolError, match="escapes|relative"):
        tools.read_file("../win.ini")


def test_list_folder_lists_generated_dirs(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    (tmp_path / "one").mkdir()
    (tmp_path / "two.bin").write_bytes(b"123")
    result = json.loads(tools.list_folder("."))
    names = {entry["name"]: entry["kind"] for entry in result["entries"]}
    assert names["one"] == "directory"
    assert names["two.bin"] == "file"


def test_list_folder_absolute(tools: WorkspaceTools, tmp_path: Path) -> None:
    folder = tmp_path.parent / "absolute-folder"
    folder.mkdir(exist_ok=True)
    (folder / "item.txt").write_text("x", encoding="utf-8")
    result = json.loads(tools.list_folder(str(folder)))
    assert result["path"] == str(folder.resolve())
    assert result["entries"][0]["name"] == "item.txt"


def test_file_info_reports_size_and_hash(tools: WorkspaceTools, tmp_path: Path) -> None:
    outside = _absolute_text_file(tmp_path.parent / "outside-info")
    info = json.loads(tools.file_info(str(outside)))
    assert info["kind"] == "file"
    assert info["size"] == outside.stat().st_size
    assert info["sha256"] == tools.file_sha256(str(outside))


def test_create_file_absolute_outside_workspace(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    folder = tmp_path.parent / "creations"
    folder.mkdir(exist_ok=True)
    target = folder / "made.txt"
    result = tools.create_file(str(target), "made content")
    assert target.read_text(encoding="utf-8") == "made content"
    assert "made.txt" in result


def test_rename_or_move_within_workspace(tools: WorkspaceTools, tmp_path: Path) -> None:
    (tmp_path / "old.txt").write_text("data", encoding="utf-8")
    tools.rename_or_move("old.txt", "new.txt")
    assert not (tmp_path / "old.txt").exists()
    assert (tmp_path / "new.txt").read_text(encoding="utf-8") == "data"


def test_rename_or_move_into_existing_directory(tools: WorkspaceTools, tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    source = _absolute_text_file(tmp_path.parent / "move-source")
    tools.rename_or_move(str(source), str(tmp_path / "sub"))
    assert (
        (tmp_path / "sub" / "outside.txt").read_text(encoding="utf-8").startswith("outside content")
    )


def test_delete_file_permanent(tools: WorkspaceTools, tmp_path: Path) -> None:
    path = tmp_path / "gone.bin"
    path.write_bytes(b"1")
    assert "Permanently deleted" in tools.delete_file("gone.bin", permanent=True)
    assert not path.exists()


def test_delete_directory_permanent_requires_empty(tools: WorkspaceTools, tmp_path: Path) -> None:
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "x").write_text("x", encoding="utf-8")
    with pytest.raises(ToolError, match="empty directory"):
        tools.delete_directory("d", permanent=True)


def test_delete_directory_recycle_then_permanent(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    folder = tmp_path.parent / "recycle-target"
    folder.mkdir(exist_ok=True)
    (folder / "f.txt").write_text("x", encoding="utf-8")
    if os.name != "nt":
        pytest.skip("Recycle Bin requires Windows")
    result = tools.delete_directory(str(folder))
    if "Recycle Bin" in result:
        assert not folder.exists()
    else:
        pytest.fail(f"Unexpected recycle response: {result}")


def test_delete_file_recycle_or_explicit_permanent_fallback(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    path = tmp_path / "recyclable.txt"
    path.write_text("x", encoding="utf-8")
    if os.name != "nt":
        pytest.skip("Recycle Bin requires Windows")
    result = tools.delete_file("recyclable.txt")  # permanent defaults to False
    if "Recycle Bin" in result:
        assert not path.exists()
    else:
        assert "permanent" in result


def test_recycle_within_bin_changes_nothing_elsewhere(tmp_path: Path) -> None:
    path = tmp_path / "binitem.txt"
    path.write_text("x", encoding="utf-8")
    recycle_to_bin(path)
    assert not path.exists()


def test_mutation_blocked_inside_protected_root(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    system_root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    with pytest.raises(ToolError, match="protected Windows system location"):
        tools.create_file(str(system_root / "edith-test-blocked.txt"), "x")


def test_verify_changes_fails_after_deletion(tools: WorkspaceTools, tmp_path: Path) -> None:
    (tmp_path / "del.txt").write_text("x", encoding="utf-8")
    tools.delete_file("del.txt", permanent=True)
    with pytest.raises(ToolError, match="does not exist"):
        tools.verify_changes(["del.txt"])


@pytest.mark.asyncio
async def test_policy_read_tools_allowed(tmp_path: Path) -> None:
    policy = PolicyEngine()
    contract = _contract(
        tmp_path, {"list_folder", "file_info", "read_file", "delete_file", "create_file"}
    )
    assert policy.decide(contract, "list_folder", {"path": "."}).allowed
    assert policy.decide(contract, "file_info", {"path": "x"}).allowed
    assert policy.decide(contract, "read_file", {"path": "x"}).allowed


def test_policy_destructive_always_confirms(tmp_path: Path) -> None:
    policy = PolicyEngine()
    contract = _contract(tmp_path, {"delete_file", "delete_directory", "rename_or_move"})
    for tool, args in (
        ("delete_file", {"path": "a.txt"}),
        ("delete_directory", {"path": "d"}),
        ("rename_or_move", {"source": "a.txt", "destination": "b.txt"}),
    ):
        decision = policy.decide(contract, tool, args)
        assert not decision.allowed
        assert decision.requires_confirmation


def test_policy_absolute_outside_approved_requires_confirmation(tmp_path: Path) -> None:
    policy = PolicyEngine()
    outside = tmp_path.parent
    contract = _contract(tmp_path, {"create_file", "replace_text"})
    assert not policy.decide(
        contract, "create_file", {"path": str(outside / "x.txt"), "content": "x"}
    ).allowed
    assert policy.decide(contract, "create_file", {"path": "inside.txt", "content": "x"}).allowed


@pytest.mark.asyncio
async def test_broker_requires_approval_for_absolute_delete(tmp_path: Path) -> None:
    outside = tmp_path.parent
    victim = outside / "victim.txt"
    victim.write_text("x", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)
    broker = ToolBroker(tools, ApprovalManager(), PolicyEngine())
    contract = _contract(tmp_path, {"delete_file"})
    outcome = await broker.invoke("task", contract, "delete_file", {"path": str(victim)})
    assert outcome.pending is not None
    assert victim.exists()


@pytest.mark.asyncio
async def test_broker_rejects_unknown_argument(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    broker = ToolBroker(tools, ApprovalManager(), PolicyEngine())
    contract = _contract(tmp_path, {"delete_file"})
    outcome = await broker.invoke("task", contract, "delete_file", {"path": "a.txt", "extra": 1})
    assert outcome.result is not None
    assert outcome.result.exit_code == 2


def test_is_within_roots(tmp_path: Path) -> None:
    roots = [tmp_path.resolve()]
    assert is_within_roots(tmp_path / "child", roots)
    assert not is_within_roots(tmp_path.parent / "sibling", roots)
