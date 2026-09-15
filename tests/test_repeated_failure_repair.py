import json
from pathlib import Path

import pytest

from edith.agent import Agent
from edith.memory import MemoryStore
from edith.tools import WorkspaceTools


@pytest.mark.asyncio
async def test_repeated_failed_call_gets_one_bounded_repair_turn(tmp_path: Path) -> None:
    (tmp_path / "test_check.py").write_text("assert True\n", encoding="utf-8")
    bad = {
        "type": "tool",
        "name": "replace_text",
        "arguments": {"path": "test_check.py", "old": "True", "new": "True", "extra": 1},
    }
    actions = [
        bad,
        bad,
        bad,
        {
            "type": "tool",
            "name": "replace_text",
            "arguments": {"path": "test_check.py", "old": "True", "new": "1 == 1"},
        },
        {
            "type": "tool",
            "name": "run_command",
            "arguments": {"program": "python", "args": ["test_check.py"], "cwd": "."},
        },
        {
            "type": "tool",
            "name": "verify_changes",
            "arguments": {"paths": ["test_check.py"]},
        },
        {"type": "final", "content": "Changed, tested, and verified test_check.py."},
    ]

    class Model:
        index = 0

        async def complete(self, messages):
            if self.index == 3:
                assert "Repeated failed replace_text call rejected" in messages[-1]["content"]
            result = json.dumps(actions[self.index])
            self.index += 1
            return result

    agent = Agent(Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"), 8)
    result = await agent.run("Update and verify test_check.py", retain_memory=False)
    assert result.status == "completed"
    assert [item["tool"] for item in result.tool_trace].count("replace_text") == 3
    assert len(result.tool_trace) == 5
