import json
from pathlib import Path

import pytest

from edith.tools import ToolError, WorkspaceTools


@pytest.mark.asyncio
async def test_command_accepts_exact_approved_root_as_working_directory(tmp_path: Path) -> None:
    (tmp_path / "test_scope.py").write_text("assert 3 * 7 == 21\n", encoding="utf-8")
    tools = WorkspaceTools(tmp_path)
    result = json.loads(await tools.run_command("python", ["test_scope.py"], str(tmp_path)))
    assert result["exit_code"] == 0


@pytest.mark.asyncio
async def test_command_still_rejects_other_absolute_directories(tmp_path: Path) -> None:
    tools = WorkspaceTools(tmp_path)
    with pytest.raises(ToolError, match="relative"):
        await tools.run_command("python", ["test_scope.py"], str(tmp_path.parent))
    nested = tmp_path / "nested"
    nested.mkdir()
    with pytest.raises(ToolError, match="relative"):
        await tools.run_command("python", ["test_scope.py"], str(nested))
