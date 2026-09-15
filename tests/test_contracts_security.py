from pathlib import Path

import pytest

from edith.contracts import TaskContract, TaskStatus
from edith.security import ApprovalManager, EmergencyStop, PolicyEngine, redact
from edith.task_manager import TaskManager


def test_task_contract_budget_and_state(tmp_path: Path) -> None:
    contract = TaskContract(
        goal="Inspect safely",
        approved_roots=[tmp_path],
        allowed_tools={"read_file"},
        max_iterations=1,
    )
    manager = TaskManager()
    manager.create(contract)
    assert manager.advance(contract.task_id).iteration == 1
    assert manager.advance(contract.task_id).status == TaskStatus.BUDGET_EXHAUSTED
    with pytest.raises(ValueError, match="Invalid task transition"):
        manager.transition(contract.task_id, TaskStatus.RUNNING)


def test_policy_respects_contract_tools(tmp_path: Path) -> None:
    contract = TaskContract(
        goal="Read only", approved_roots=[tmp_path], allowed_tools={"read_file"}
    )
    policy = PolicyEngine()
    assert policy.decide(contract, "read_file", {"path": "a.py"}).allowed
    assert not policy.decide(contract, "replace_text", {}).allowed


def test_approval_is_exact_and_single_use() -> None:
    approvals = ApprovalManager()
    token = approvals.issue("task", "run_command", {"args": ["test"]})
    assert not approvals.consume(token, "task", "run_command", {"args": ["publish"]})
    assert not approvals.consume(token, "task", "run_command", {"args": ["test"]})
    valid = approvals.issue("task", "run_command", {"args": ["test"]})
    assert approvals.consume(valid, "task", "run_command", {"args": ["test"]})
    assert not approvals.consume(valid, "task", "run_command", {"args": ["test"]})


def test_redaction_and_emergency_stop(tmp_path: Path) -> None:
    value = redact("api_key=abcdefghijklmnop at C:\\Users\\Alice\\project")
    assert "abcdefghijklmnop" not in value
    assert "Alice" not in value
    stop = EmergencyStop(tmp_path / "STOP")
    stop.activate()
    assert stop.active
    stop.clear()
    assert not stop.active
