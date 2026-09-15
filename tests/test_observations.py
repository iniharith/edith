"""Tests for optional observation compression with bounded original retention."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from edith.agent import Agent
from edith.contracts import TaskContract
from edith.memory import MemoryStore
from edith.observations import ObservationCompressor, ObservationStore
from edith.security import ApprovalManager, PolicyEngine
from edith.tools import ToolBroker, WorkspaceTools


class _CompressionResult:
    def __init__(self, compressed: str) -> None:
        self.compressed = compressed


LARGE = "lorem ipsum dolor sit amet " * 500  # ~12k chars


@pytest.fixture
def compressor() -> ObservationCompressor:
    return ObservationCompressor(enabled=True, min_chars=100)


async def test_disabled_passthrough() -> None:
    obs = ObservationCompressor(enabled=False, min_chars=100)
    assert await obs.compress("task", LARGE) == LARGE


async def test_below_threshold_passthrough() -> None:
    obs = ObservationCompressor(enabled=True, min_chars=1_000_000)
    assert await obs.compress("task", LARGE) == LARGE


async def test_compressed_wraps_and_retains_original(compressor: ObservationCompressor) -> None:
    def engine(text: str) -> str:
        return text[:100] + "…(truncated)"

    compressor.engine = engine
    task_id = "t1"
    rendered = await compressor.compress(task_id, LARGE)
    assert "<observations_compressed" in rendered
    assert "original_chars=" in rendered
    marker_start = rendered.index("key=") + 4
    key = rendered[marker_start : marker_start + 16]
    assert compressor.retrieve(task_id, key) == LARGE


async def test_engine_result_object_supported(compressor: ObservationCompressor) -> None:
    compressor.engine = lambda text: _CompressionResult(text[:200])
    task_id = "t2"
    rendered = await compressor.compress(task_id, LARGE)
    assert rendered.startswith("<observations_compressed")


async def test_engine_none_passthrough(compressor: ObservationCompressor) -> None:
    compressor.engine = lambda text: None
    assert await compressor.compress("t3", LARGE) == LARGE


async def test_engine_failure_passthrough(compressor: ObservationCompressor) -> None:
    def engine(text: str) -> str:
        raise RuntimeError("headroom unavailable")

    compressor.engine = engine
    assert await compressor.compress("t4", LARGE) == LARGE


async def test_no_savings_passthrough(compressor: ObservationCompressor) -> None:
    compressor.engine = lambda text: text[: len(text) - 2]
    assert await compressor.compress("t5", LARGE) == LARGE


def test_engine_raises_import_error_passthrough(compressor: ObservationCompressor) -> None:
    import asyncio

    import edith.observations as obs_module

    def failing_import(name: str) -> object:
        raise ImportError(name)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(obs_module.importlib, "import_module", failing_import)
        assert asyncio.run(compressor.compress("t6", LARGE)) == LARGE


def test_store_round_trip_and_clear() -> None:
    store = ObservationStore()
    assert store.put("a", "k1", "hello")
    assert store.get("a", "k1") == "hello"
    assert store.get("a", "missing") is None
    store.clear("a")
    assert store.get("a", "k1") is None


def test_store_per_task_lru_eviction() -> None:
    store = ObservationStore(max_entries_per_task=2)
    assert store.put("a", "k1", "one")
    assert store.put("a", "k2", "two")
    assert store.put("a", "k3", "three")
    assert store.get("a", "k1") is None
    assert store.get("a", "k2") == "two"
    assert store.get("a", "k3") == "three"


def test_store_global_budget_eviction() -> None:
    store = ObservationStore(max_chars_global=10, max_chars_per_task=100)
    assert store.put("a", "k1", "aaaaaa")
    assert store.put("b", "k2", "bbbbbb")
    remaining = store.stats()["chars"]
    assert remaining <= 10


def test_store_rejects_oversized_single_entry() -> None:
    store = ObservationStore(max_chars_per_task=5)
    assert not store.put("a", "k1", "abcdef")


def test_compressor_retrieval_is_task_scoped(compressor: ObservationCompressor) -> None:
    def engine(text: str) -> str:
        return text[:50]

    compressor.engine = engine
    rendered_a = await_compress(compressor, "task_a", LARGE)
    rendered_b = await_compress(compressor, "task_b", LARGE)
    key_a = rendered_a.split("key=")[1].split()[0]
    key_b = rendered_b.split("key=")[1].split()[0]
    assert compressor.retrieve("task_a", key_a) == LARGE
    assert compressor.retrieve("task_b", key_b) == LARGE
    assert compressor.retrieve("task_b", key_a) is None


async def test_store_overflow_falls_back_to_original() -> None:
    obs = ObservationCompressor(
        enabled=True, min_chars=10, store=ObservationStore(max_chars_per_task=50)
    )

    def engine(text: str) -> str:
        return text[:20]

    obs.engine = engine
    assert await obs.compress("t8", LARGE) == LARGE


def await_compress(compressor: ObservationCompressor, task_id: str, text: str) -> str:
    import asyncio

    return asyncio.run(compressor.compress(task_id, text))


def _broker(tmp_path: Path) -> ToolBroker:
    return ToolBroker(
        WorkspaceTools(tmp_path),
        ApprovalManager(),
        PolicyEngine(),
        observation_store=ObservationStore(),
    )


def _contract(tmp_path: Path) -> TaskContract:
    return TaskContract(
        goal="recover",
        approved_roots=[tmp_path],
        allowed_tools={"retrieve_observation"},
        max_iterations=3,
    )


async def _invoke(broker: ToolBroker, tmp_path: Path, task_id: str, key: str) -> dict:
    outcome = await broker.invoke(
        task_id=task_id,
        contract=_contract(tmp_path),
        tool="retrieve_observation",
        arguments={"key": key},
    )
    assert outcome.result is not None
    return outcome.result.model_dump()


async def test_dispatcher_retrieves_stored_original(tmp_path: Path) -> None:
    broker = _broker(tmp_path)
    assert broker.observation_store is not None
    broker.observation_store.put("taskA", "key9", "exact original text")
    result = await _invoke(broker, tmp_path, "taskA", "key9")
    assert result["exit_code"] == 0
    assert result["stdout"] == "exact original text"
    assert result["verification_status"] == "observed"
    assert result["security_classification"] == "safe"


async def test_dispatcher_missing_key_is_explicit(tmp_path: Path) -> None:
    result = await _invoke(_broker(tmp_path), tmp_path, "taskA", "unknown-key")
    assert result["exit_code"] == 2
    assert result["verification_status"] == "invalid_call"
    assert "evicted or expired" in result["stderr"]


async def test_dispatcher_retrieval_is_task_scoped(tmp_path: Path) -> None:
    broker = _broker(tmp_path)
    assert broker.observation_store is not None
    broker.observation_store.put("taskA", "key9", "secret original")
    assert (await _invoke(broker, tmp_path, "taskA", "key9"))["stdout"] == "secret original"
    missing = await _invoke(broker, tmp_path, "taskB", "key9")
    assert missing["exit_code"] == 2
    assert "found" in missing["stderr"]


async def test_dispatcher_retrieval_disabled_is_explicit(tmp_path: Path) -> None:
    broker = ToolBroker(WorkspaceTools(tmp_path), ApprovalManager(), PolicyEngine())
    result = await _invoke(broker, tmp_path, "taskA", "key9")
    assert result["exit_code"] == 2
    assert "not enabled" in result["stderr"]
    assert result["security_classification"] == "blocked"


async def test_dispatcher_retrieval_arguments_are_validated(tmp_path: Path) -> None:
    broker = _broker(tmp_path)
    outcome = await broker.invoke(
        task_id="taskA",
        contract=_contract(tmp_path),
        tool="retrieve_observation",
        arguments={"key": "k", "extra": 1},
    )
    assert outcome.result is not None
    assert outcome.result.exit_code == 2
    assert "Unknown arguments" in outcome.result.stderr


async def test_dispatcher_retrieval_output_is_bounded(tmp_path: Path) -> None:
    broker = _broker(tmp_path)
    assert broker.observation_store is not None
    broker.observation_store.put("taskA", "key9", "x" * 300_000)
    result = await _invoke(broker, tmp_path, "taskA", "key9")
    assert result["exit_code"] == 0
    assert len(result["stdout"]) == ToolBroker._RETRIEVE_BOUND
    assert "truncated" in result["stderr"]


class _RecoveringModel:
    def __init__(self, tool_action_json: str) -> None:
        self.tool_action_json = tool_action_json
        self.turn = 0
        self.seen_observation = ""
        self.retrieved_observation = ""

    async def complete(self, messages):
        last_user = next(
            (
                message["content"]
                for message in reversed(messages)
                if message["role"] == "user" and isinstance(message["content"], str)
            ),
            "",
        )
        if self.turn == 0:
            self.turn += 1
            return self.tool_action_json
        if self.turn == 1:
            self.turn += 1
            self.seen_observation = last_user
            key = last_user.split("key=")[1].split()[0]
            return f'{{"type":"tool","name":"retrieve_observation","arguments":{{"key":"{key}"}}}}'
        self.turn += 1
        self.retrieved_observation = last_user
        return '{"type":"final","content":"Recovered the original."}'


class _VerificationTools(WorkspaceTools):
    async def run_command(self, program, args=None, cwd="."):
        return json.dumps({"exit_code": 0, "output": LARGE})


class _VerificationModel:
    def __init__(self) -> None:
        self.turn = 0
        self.command_observation = ""
        self.retrieved_observation = ""

    async def complete(self, messages):
        last_user = next(
            (
                message["content"]
                for message in reversed(messages)
                if message["role"] == "user" and isinstance(message["content"], str)
            ),
            "",
        )
        if self.turn == 0:
            self.turn = 1
            return (
                '{"type":"tool","name":"create_file","arguments":'
                '{"path":"check.py","content":"print(42)\\n"}}'
            )
        if self.turn == 1:
            self.turn = 2
            return (
                '{"type":"tool","name":"run_command","arguments":'
                '{"program":"python","args":["test_check.py"],"cwd":"."}}'
            )
        if self.turn == 2:
            self.turn = 3
            self.command_observation = next(
                (
                    message["content"]
                    for message in reversed(messages)
                    if message["role"] == "user"
                    and isinstance(message["content"], str)
                    and "<observations_compressed" in message["content"]
                ),
                "",
            )
            return '{"type":"tool","name":"verify_changes","arguments":{"paths":["check.py"]}}'
        if self.turn == 3:
            self.turn = 4
            key = self.command_observation.split("key=")[1].split()[0]
            return f'{{"type":"tool","name":"retrieve_observation","arguments":{{"key":"{key}"}}}}'
        self.turn = 5
        self.retrieved_observation = last_user
        return '{"type":"final","content":"Verified with full evidence."}'


@pytest.mark.asyncio
async def test_verification_uses_original_results_with_compression(tmp_path: Path) -> None:
    observations = ObservationCompressor(enabled=True, min_chars=1, store=ObservationStore())
    observations.engine = lambda text: text[:50]
    model = _VerificationModel()
    agent = Agent(
        model,
        _VerificationTools(tmp_path),
        MemoryStore(tmp_path / "memory.db"),
        observations=observations,
    )
    result = await agent.run("Create and verify check.py")
    assert result.status == "completed"
    assert result.changed_files == ("check.py",)
    tools = [event["tool"] for event in result.tool_trace]
    assert tools == ["create_file", "run_command", "verify_changes", "retrieve_observation"]
    command_event = result.tool_trace[1]
    assert command_event["verification_status"] == "passed"
    assert "lorem ipsum dolor sit amet " in command_event["stdout"]
    assert any("verification command completed" in item for item in result.verification_evidence)
    assert any("independently reread and hashed" in item for item in result.verification_evidence)
    assert "<observations_compressed" in model.command_observation
    assert "lorem ipsum dolor sit amet " not in model.command_observation
    assert "lorem ipsum dolor sit amet " in model.retrieved_observation
    assert "<observations_compressed" not in model.retrieved_observation
    assert observations.store.stats()["tasks"] == 0


@pytest.mark.asyncio
async def test_agent_retrieves_compressed_original_through_dispatcher(
    tmp_path: Path,
) -> None:
    (tmp_path / "big.txt").write_text(LARGE, encoding="utf-8")
    observations = ObservationCompressor(enabled=True, min_chars=1, store=ObservationStore())
    observations.engine = lambda text: text[:60]
    model = _RecoveringModel('{"type":"tool","name":"read_file","arguments":{"path":"big.txt"}}')
    agent = Agent(
        model,
        WorkspaceTools(tmp_path),
        MemoryStore(tmp_path / "memory.db"),
        observations=observations,
    )
    result = await agent.run("Recover the full text")
    assert result.status == "completed"
    assert [event["tool"] for event in result.tool_trace] == [
        "read_file",
        "retrieve_observation",
    ]
    assert "<observations_compressed" in model.seen_observation
    assert "lorem ipsum dolor sit amet " not in model.seen_observation
    assert "retrieve_observation tool" in model.seen_observation
    assert "lorem ipsum dolor sit amet " in model.retrieved_observation
    assert "<observations_compressed" not in model.retrieved_observation
    assert result.tool_trace[1]["exit_code"] == 0
    assert observations.store.stats()["tasks"] == 0
