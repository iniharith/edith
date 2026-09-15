import json
from pathlib import Path

import pytest

from edith.agent import Agent
from edith.contracts import TaskContract
from edith.memory import MemoryStore
from edith.tools import WorkspaceTools


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["command", "file"])
async def test_verification_only_contract_needs_no_mutation(tmp_path: Path, kind: str) -> None:
    (tmp_path / "test_ok.py").write_text("assert True\n", encoding="utf-8")
    action = (
        {"type": "tool", "name": "run_command",
         "arguments": {"program": "python", "args": ["test_ok.py"]}}
        if kind == "command" else
        {"type": "tool", "name": "verify_changes", "arguments": {"paths": ["test_ok.py"]}}
    )
    responses = iter([action, {"type": "final", "content": "Verified existing file."}])

    class Model:
        async def complete(self, messages):
            return json.dumps(next(responses))

    contract = TaskContract(
        goal="Verify existing file", approved_roots=[tmp_path],
        allowed_tools={"run_command", "verify_changes"}, max_iterations=2,
        require_successful_command=kind == "command",
        require_file_verification=kind == "file",
    )
    agent = Agent(Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    result = await agent.run(
        contract.goal, contract=contract, retain_memory=False
    )
    assert result.status == "completed"
    assert result.changed_files == ()


@pytest.mark.asyncio
async def test_file_hash_does_not_hide_missing_test_then_agent_can_complete(tmp_path: Path) -> None:
    (tmp_path / "test_sample.py").write_text("assert 1 == 1\n")
    actions = [
        {
            "type": "tool",
            "name": "replace_text",
            "arguments": {"path": "test_sample.py", "old": "1 == 1", "new": "2 == 2"},
        },
        {"type": "tool", "name": "verify_changes", "arguments": {"paths": ["test_sample.py"]}},
        {"type": "final", "content": "Done without testing."},
        {
            "type": "tool",
            "name": "run_command",
            "arguments": {"program": "python", "args": ["test_sample.py"], "cwd": "."},
        },
        {"type": "final", "content": "Tests and independent reread passed."},
    ]

    class Model:
        calls = 0

        async def complete(self, messages):
            if self.calls in {2, 3}:
                guidance = messages[-1]["content"]
                assert '"file_reread_passed": true' in guidance
                assert '"test_or_build_passed": false' in guidance
                remaining = guidance.split('"remaining": ')[1]
                assert "run_command:" in remaining
                assert "verify_changes:" not in remaining
            action = actions[self.calls]
            self.calls += 1
            return json.dumps(action)

    agent = Agent(Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"), 6)
    result = await agent.run("Update the assertion and test it", retain_memory=False)
    assert result.status == "completed"
    assert [event["tool"] for event in result.tool_trace] == [
        "replace_text",
        "verify_changes",
        "run_command",
    ]
    assert result.steps == 5


@pytest.mark.asyncio
async def test_explicit_completion_requirements_reject_unsupported_final(
    tmp_path: Path,
) -> None:
    (tmp_path / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / "test_module.py").write_text(
        "from module import VALUE\nassert VALUE == 2\n", encoding="utf-8"
    )
    actions = [
        {"type": "final", "content": "Done."},
        {
            "type": "tool",
            "name": "replace_text",
            "arguments": {"path": "module.py", "old": "1", "new": "2"},
        },
        {"type": "final", "content": "Done."},
        {
            "type": "tool",
            "name": "run_command",
            "arguments": {"program": "python", "args": ["test_module.py"], "cwd": "."},
        },
        {"type": "final", "content": "Done."},
        {
            "type": "tool",
            "name": "verify_changes",
            "arguments": {"paths": ["module.py"]},
        },
        {"type": "final", "content": "Changed and verified module.py."},
    ]

    class Model:
        calls = 0

        async def complete(self, messages):
            action = actions[self.calls]
            self.calls += 1
            return json.dumps(action)

    contract = TaskContract(
        goal="Change and verify module.py",
        approved_roots=[tmp_path],
        allowed_tools={"replace_text", "run_command", "verify_changes"},
        max_iterations=8,
        require_workspace_change=True,
        require_successful_command=True,
        require_file_verification=True,
    )
    result = await Agent(
        Model(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"), 8
    ).run(contract.goal, contract=contract, retain_memory=False)

    assert result.status == "completed"
    assert result.steps == 7
    assert result.changed_files == ("module.py",)
    assert (tmp_path / "module.py").read_text(encoding="utf-8") == "VALUE = 2\n"
