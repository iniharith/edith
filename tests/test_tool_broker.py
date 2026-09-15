from pathlib import Path
from typing import Any

import pytest

from edith.contracts import TaskContract
from edith.security import ApprovalManager, PolicyEngine
from edith.tools import ToolBroker, WorkspaceTools


@pytest.mark.asyncio
async def test_broker_detects_files_changed_by_command(tmp_path: Path) -> None:
    (tmp_path / "writer.py").write_text(
        "from pathlib import Path\nPath('output.txt').write_text('made')\n", encoding="utf-8"
    )
    contract = TaskContract(
        goal="Run writer",
        approved_roots=[tmp_path],
        allowed_tools={"run_command"},
    )
    broker = ToolBroker(WorkspaceTools(tmp_path), ApprovalManager(), PolicyEngine())
    outcome = await broker.invoke(
        contract.task_id,
        contract,
        "run_command",
        {"program": "python", "args": ["writer.py"], "cwd": "."},
    )
    assert outcome.result is not None
    assert outcome.result.exit_code == 0
    assert "output.txt" in outcome.result.changed_files
    assert outcome.result.verification_status == "pending_independent_verification"


@pytest.mark.asyncio
async def test_broker_requires_exact_call_approval(tmp_path: Path) -> None:
    approvals = ApprovalManager()
    contract = TaskContract(
        goal="Create file",
        approved_roots=[tmp_path],
        allowed_tools={"create_file"},
        requires_confirmation={"create_file"},
    )
    broker = ToolBroker(WorkspaceTools(tmp_path), approvals, PolicyEngine())
    arguments = {"path": "approved.txt", "content": "yes"}
    pending = await broker.invoke(contract.task_id, contract, "create_file", arguments)
    assert pending.pending is not None
    token = approvals.issue_call(
        contract.task_id,
        pending.pending.call_id,
        pending.pending.tool,
        pending.pending.arguments,
    )
    result = await broker.invoke(
        contract.task_id,
        contract,
        "create_file",
        arguments,
        call_id=pending.pending.call_id,
        approval_token=token,
    )
    assert result.result is not None
    assert result.result.exit_code == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("args", [None, "test_check.py", [None], {"command": "test"}])
async def test_broker_rejects_invalid_command_args_before_policy(
    tmp_path: Path, args: Any
) -> None:
    contract = TaskContract(
        goal="Run a check", approved_roots=[tmp_path], allowed_tools={"run_command"}
    )
    broker = ToolBroker(WorkspaceTools(tmp_path), ApprovalManager(), PolicyEngine())

    outcome = await broker.invoke(
        contract.task_id, contract, "run_command", {"program": "python", "args": args}
    )

    assert outcome.result is not None
    assert outcome.result.exit_code == 2
    assert outcome.result.verification_status == "invalid_call"
    assert "array of strings" in outcome.result.stderr
    assert outcome.result.changed_files == []


@pytest.mark.parametrize('args', [['--help'], ['--collect-only'], ['--version'], ['--fixtures']])
def test_listing_checks_are_not_credited_as_executed_tests(args: list[str]) -> None:
    assert not ToolBroker.is_verification_command({'program': 'pytest', 'args': args})
    assert not ToolBroker.is_verification_command(
        {'program': 'python', 'args': ['-m', 'pytest', *args]}
    )
