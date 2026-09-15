"""Validated observable conversations for assistant-only action training."""

from __future__ import annotations

from typing import Any

from edith.agent.actions import parse_action
from edith.persona import SYSTEM_PROMPT


def action_conversation(example: dict[str, Any]) -> list[dict[str, str]]:
    supplied = example.get("messages")
    if supplied is None:
        response = str(example["candidate_response"])
        # Legacy approved demonstrations used prose for the last answer.
        try:
            parse_action(response)
        except ValueError:
            from edith.agent.actions import FinalAction

            response = FinalAction(type="final", content=response).model_dump_json()
        supplied = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": str(example["task"])},
            {"role": "assistant", "content": response},
        ]
    if not isinstance(supplied, list) or not supplied:
        raise ValueError("Training requires a nonempty conversation")
    messages: list[dict[str, str]] = []
    for item in supplied:
        if not isinstance(item, dict) or item.get("role") not in {"system", "user", "assistant"}:
            raise ValueError("Invalid training message")
        if not isinstance(item.get("content"), str):
            raise ValueError("Training message content must be text")
        message = {"role": item["role"], "content": item["content"]}
        if message["role"] == "assistant":
            parse_action(message["content"])
        messages.append(message)
    if messages[-1]["role"] != "assistant":
        raise ValueError("Training conversation must end with an assistant action")
    return messages


def mask_final_action(full_ids: list[int], prompt_ids: list[int]) -> list[int]:
    """Only supervise the final action; never silently train a truncated target."""
    if full_ids[: len(prompt_ids)] != prompt_ids:
        raise ValueError("Chat template prefix differs from the training conversation")
    if len(full_ids) <= len(prompt_ids):
        raise ValueError("Sequence length truncates every assistant target token")
    return [-100] * len(prompt_ids) + full_ids[len(prompt_ids) :]
