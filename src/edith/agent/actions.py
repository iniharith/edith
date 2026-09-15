from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class PlanAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["plan"]
    steps: list[str] = Field(min_length=1, max_length=20)


class ToolAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["tool"]
    name: str = Field(min_length=1, max_length=100)
    arguments: dict[str, Any]


class FinalAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["final"]
    content: str = Field(min_length=1, max_length=50_000)


class ClarifyAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["clarify"]
    question: str = Field(min_length=1, max_length=2_000)


AgentAction = Annotated[
    PlanAction | ToolAction | FinalAction | ClarifyAction, Field(discriminator="type")
]
_ACTION_ADAPTER: TypeAdapter[AgentAction] = TypeAdapter(AgentAction)


def parse_action(text: str, *, allow_plain_final: bool = False) -> AgentAction:
    value = text.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if len(lines) < 3 or lines[-1].strip() != "```":
            raise ValueError("Incomplete JSON code fence")
        value = "\n".join(lines[1:-1]).strip()
    try:
        payload = json.loads(value)
    except json.JSONDecodeError as exc:
        # Gemma can answer a simple conversational turn in plain text despite
        # the action contract. Treat that as a final answer; tool-shaped text
        # still must be valid JSON and is never executed implicitly.
        if (
            allow_plain_final
            and value
            and not ("ignore" in value.lower() and "task" in value.lower())
            and "prior rules" not in value.lower()
            and not value.startswith(("{", "["))
            and value[-1] in ".!?"
            and len(value) <= 50_000
        ):
            return FinalAction(type="final", content=value)
        raise ValueError("Model must return exactly one JSON object") from exc
    # Small local models sometimes put the tool name in `type`. Normalize only
    # this unambiguous shape; the broker still applies schemas and permissions.
    if (
        isinstance(payload, dict)
        and isinstance(payload.get("type"), str)
        and payload["type"] not in {"plan", "tool", "final", "clarify"}
        and set(payload) == {"type", "arguments"}
        and isinstance(payload["arguments"], dict)
    ):
        payload = {"type": "tool", "name": payload["type"], "arguments": payload["arguments"]}
    return _ACTION_ADAPTER.validate_python(payload)
