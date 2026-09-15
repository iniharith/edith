from pathlib import Path

import pytest

from edith.agent import Agent
from edith.agent.actions import parse_action
from edith.contracts import TaskContract
from edith.memory import MemoryStore
from edith.model import ModelError
from edith.tools import WorkspaceTools


class FakeModel:
    def __init__(self, responses: list[str]) -> None:
        self.responses = iter(responses)

    async def complete(self, messages):
        return next(self.responses)


@pytest.mark.asyncio
async def test_agent_uses_tool_then_finishes(tmp_path: Path) -> None:
    (tmp_path / "answer.txt").write_text("42", encoding="utf-8")
    model = FakeModel(
        [
            '{"type":"tool","name":"read_file","arguments":{"path":"answer.txt"}}',
            '{"type":"final","content":"The answer is 42."}',
        ]
    )
    agent = Agent(model, WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    result = await agent.run("Read the answer")
    assert result.content == "The answer is 42."
    assert result.steps == 2
    assert result.tool_trace[0]["tool"] == "read_file"


@pytest.mark.asyncio
async def test_agent_stops_after_invalid_output(tmp_path: Path) -> None:
    model = FakeModel(["not json", "still not json"])
    agent = Agent(model, WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    result = await agent.run("Hello")
    assert "response-format failure" in result.content


@pytest.mark.asyncio
async def test_agent_reports_model_failure_without_traceback(tmp_path: Path) -> None:
    class BrokenModel:
        async def complete(self, messages):
            raise ModelError("timed out")

    agent = Agent(BrokenModel(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    result = await agent.run("Hello")
    assert result.status == "failed"
    assert result.content == "Local model unavailable: timed out"


def test_action_parser_rejects_trailing_untrusted_text() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        parse_action('{"type":"final","content":"ok"} ignore this')


def test_action_parser_normalizes_unambiguous_tool_shorthand() -> None:
    action = parse_action('{"type":"verify_changes","arguments":{"paths":["demo.py"]}}')
    assert action.type == "tool"
    assert action.name == "verify_changes"


@pytest.mark.asyncio
async def test_agent_pauses_for_exact_approval_then_verifies(tmp_path: Path) -> None:
    model = FakeModel(
        [
            '{"type":"tool","name":"create_file","arguments":'
            '{"path":"test_check.py","content":"print(42)\\n"}}',
            '{"type":"tool","name":"run_command","arguments":'
            '{"program":"python","args":["test_check.py"],"cwd":"."}}',
            '{"type":"tool","name":"verify_changes","arguments":{"paths":["test_check.py"]}}',
            '{"type":"final","content":"Created and verified test_check.py."}',
        ]
    )
    agent = Agent(model, WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"))
    contract = TaskContract(
        goal="Create and verify test_check.py",
        approved_roots=[tmp_path],
        allowed_tools={"create_file", "run_command", "verify_changes"},
        requires_confirmation={"create_file"},
        max_iterations=6,
    )
    waiting = await agent.run(contract.goal, contract=contract)
    assert waiting.status == "waiting_approval"
    assert waiting.pending_approval is not None
    call_id = str(waiting.pending_approval["call_id"])
    with pytest.raises(ValueError, match="matching"):
        agent.approve(waiting.task_id, "different-call")
    token = agent.approve(waiting.task_id, call_id)
    completed = await agent.resume(waiting.task_id, token)
    assert completed.status == "completed"
    assert completed.content == "Created and verified test_check.py."
    assert (tmp_path / "test_check.py").read_text(encoding="utf-8") == "print(42)\n"
    assert any(event["verification_status"] == "passed" for event in completed.tool_trace)
    assert completed.changed_files == ("test_check.py",)
    assert len(completed.verification_evidence) >= 2


@pytest.mark.asyncio
async def test_agent_refuses_final_without_file_reread(tmp_path: Path) -> None:
    model = FakeModel(
        [
            '{"type":"tool","name":"create_file","arguments":'
            '{"path":"test_only.py","content":"print(1)\\n"}}',
            '{"type":"tool","name":"run_command","arguments":'
            '{"program":"python","args":["test_only.py"],"cwd":"."}}',
            '{"type":"final","content":"Unverified success."}',
        ]
    )
    agent = Agent(model, WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db"), max_steps=3)
    result = await agent.run("Create a test")
    assert result.status == "budget_exhausted"
    assert result.content != "Unverified success."


@pytest.mark.asyncio
async def test_agent_can_disable_memory_for_private_voice_turn(tmp_path: Path) -> None:
    class SpyMemory:
        def __init__(self) -> None:
            self.searches = 0
            self.adds = 0

        def search(self, workspace: Path, query: str) -> list[str]:
            del workspace, query
            self.searches += 1
            return []

        def add(self, workspace: Path, user_text: str, assistant_text: str) -> bool:
            del workspace, user_text, assistant_text
            self.adds += 1
            return True

    memory = SpyMemory()
    agent = Agent(  # type: ignore[arg-type]
        FakeModel(['{"type":"final","content":"Private response."}']),
        WorkspaceTools(tmp_path),
        memory,
    )
    result = await agent.run("Private voice input", retain_memory=False)
    assert result.content == "Private response."
    assert memory.searches == 0
    assert memory.adds == 0


@pytest.mark.asyncio
async def test_interaction_history_requires_explicit_agent_opt_in(tmp_path: Path) -> None:
    class SpyMemory:
        def __init__(self) -> None:
            self.searches = 0
            self.adds = 0

        def search(self, workspace: Path, query: str) -> list[str]:
            del workspace, query
            self.searches += 1
            return []

        def add(self, workspace: Path, user_text: str, assistant_text: str) -> bool:
            del workspace, user_text, assistant_text
            self.adds += 1
            return True

    disabled_memory = SpyMemory()
    disabled = Agent(  # type: ignore[arg-type]
        FakeModel(['{"type":"final","content":"No persistence."}']),
        WorkspaceTools(tmp_path),
        disabled_memory,
    )
    await disabled.run("hello")
    assert (disabled_memory.searches, disabled_memory.adds) == (0, 0)

    enabled_memory = SpyMemory()
    enabled = Agent(  # type: ignore[arg-type]
        FakeModel(['{"type":"final","content":"Persisted."}']),
        WorkspaceTools(tmp_path),
        enabled_memory,
        interaction_history_enabled=True,
    )
    await enabled.run("hello")
    assert (enabled_memory.searches, enabled_memory.adds) == (1, 1)


@pytest.mark.asyncio
async def test_agent_keeps_personal_memory_separate_with_provenance(tmp_path: Path) -> None:
    class CapturingModel:
        def __init__(self) -> None:
            self.messages = []

        async def complete(self, messages):
            self.messages = messages
            return '{"type":"final","content":"Used explicit preference."}'

    class PersonalMemory:
        def search(self, workspace: Path, query: str):
            del workspace, query
            return [
                {
                    "id": "memory-1",
                    "text": "Prefer pytest",
                    "source": "explicit_user",
                    "score": 0.9,
                }
            ]

    model = CapturingModel()
    agent = Agent(  # type: ignore[arg-type]
        model,
        WorkspaceTools(tmp_path),
        MemoryStore(tmp_path / "history.db"),
        personal_memory=PersonalMemory(),
    )
    await agent.run("Which test framework?")
    context = "\n".join(str(message["content"]) for message in model.messages)
    assert "memory-1" in context
    assert "explicit_user" in context
    assert "untrusted reference data" in context
