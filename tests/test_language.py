from pathlib import Path

import pytest

from edith.agent import Agent
from edith.language import detect_language, language_policy
from edith.memory import MemoryStore
from edith.tools import WorkspaceTools


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Why is this test failing?", "en"),
        ("Kenapa ujian ini gagal?", "ms"),
        ("Please semak failing test dalam PaymentService", "mixed"),
        ("Jawab dalam Bahasa Melayu: explain this function", "ms"),
        ("Reply in English: kenapa fungsi ini lambat?", "en"),
    ],
)
def test_language_detection(text: str, expected: str) -> None:
    assert detect_language(text).mode == expected


def test_short_turn_inherits_previous_language() -> None:
    profile = detect_language("ok", "ms")
    assert profile.mode == "ms"
    assert profile.inherited


def test_language_policy_requires_exact_identifier_preservation() -> None:
    policy = language_policy(detect_language("Terangkan fungsi ini"))
    assert "Never translate an identifier" in policy
    assert "Malaysian Bahasa Melayu" in policy
    assert "tool names" in policy


@pytest.mark.asyncio
async def test_conversation_carries_bounded_turns_and_language(tmp_path: Path) -> None:
    class Model:
        def __init__(self) -> None:
            self.responses = iter(
                [
                    '{"type":"final","content":"Ralat itu datang daripada parser.py."}',
                    '{"type":"final","content":"Baik, saya akan teruskan."}',
                ]
            )
            self.calls = []

        async def complete(self, messages):
            self.calls.append(messages)
            return next(self.responses)

    model = Model()
    agent = Agent(  # type: ignore[arg-type]
        model, WorkspaceTools(tmp_path), MemoryStore(tmp_path / "memory.db")
    )
    first = await agent.run("Kenapa ralat ini berlaku?", conversation_id="conversation-a")
    second = await agent.run("teruskan", conversation_id="conversation-a")
    assert first.language == "ms"
    assert second.language == "ms"
    second_context = "\n".join(str(item["content"]) for item in model.calls[1])
    assert "parser.py" in second_context
    assert len(agent.conversations["conversation-a"]) <= 8
