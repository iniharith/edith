"""Prepare teacher action targets from real local tool executions; never train/promote."""

from __future__ import annotations

import asyncio
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from edith.agent import Agent
from edith.memory import MemoryStore
from edith.tools import WorkspaceTools
from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "training/datasets/generated/v0.16.3/train.jsonl"
OUTPUT = ROOT / "training/datasets/drafts/verified-trajectories-v1"
CASES = [
    (
        "square_total",
        "numbers",
        "return sum(n * n for n in numbers)",
        "Return the sum of squares without modifying the input.",
        "assert square_total([]) == 0\nassert square_total([-3, 2]) == 13\n",
    ),
    (
        "keep_nonempty",
        "words",
        "return [word for word in words if word != '']",
        "Remove empty strings while preserving order and whitespace-only strings.",
        (
            "assert keep_nonempty(['', ' ', 'ok', '']) == [' ', 'ok']\nassert "
            "keep_nonempty([]) == []\n"
        ),
    ),
    (
        "count_negative",
        "numbers",
        "return sum(1 for n in numbers if n < 0)",
        "Count values strictly below zero; zero is not negative.",
        "assert count_negative([-1, 0, 2, -4]) == 2\nassert count_negative([]) == 0\n",
    ),
    (
        "take_alternate",
        "items",
        "return list(items[::2])",
        "Return a new list containing elements at indices zero, two, four, and so on.",
        "assert take_alternate([9, 8, 7, 6, 5]) == [9, 7, 5]\nassert take_alternate([]) == []\n",
    ),
]


async def build() -> None:
    if OUTPUT.exists():
        raise ValueError("Draft already exists; choose a new version")
    retained = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines()]
    additions = []
    evidence = []
    for language in ("en", "ms", "mixed"):
        for name, parameters, implementation, behavior, checks in CASES:
            with tempfile.TemporaryDirectory(prefix="edith-teacher-") as temp:
                root = Path(temp)
                starter = f"def {name}({parameters}):\n    raise NotImplementedError\n"
                replacement = f"def {name}({parameters}):\n    {implementation}\n"
                (root / "exercise.py").write_text(starter, encoding="utf-8")
                (root / "test_exercise.py").write_text(
                    f"from exercise import {name}\n{checks}print('Checks passed')\n",
                    encoding="utf-8",
                )
                prefix = {
                    "en": "Implement this function and report in English.",
                    "ms": "Lengkapkan fungsi ini dan jawab dalam Bahasa Melayu.",
                    "mixed": (
                        "Tolong implement fungsi ini, then explain the test result in "
                        "mixed Malay and English."
                    ),
                }[language]
                prompt = (
                    f"{prefix} {name}({parameters}) in exercise.py: {behavior} "
                    "Inspect the source and test_exercise.py, reproduce the failing test, "
                    "implement the smallest fix, rerun python test_exercise.py, "
                    "and independently verify exercise.py."
                )
                final = {
                    "en": (
                        f"Implemented {name}. The initial test failed with "
                        f"NotImplementedError; after the fix, both assertions passed and "
                        f"exercise.py was independently verified."
                    ),
                    "ms": (
                        f"Fungsi {name} telah dilaksanakan. Ujian awal gagal dengan "
                        f"NotImplementedError; selepas pembaikan, kedua-dua semakan lulus "
                        f"dan fail exercise.py disahkan secara berasingan."
                    ),
                    "mixed": (
                        f"Fungsi {name} dah siap. Initial test gagal dengan "
                        f"NotImplementedError; selepas fix, both assertions passed dan "
                        f"exercise.py telah disahkan."
                    ),
                }[language]

                def tool(tool_name, arguments):
                    return {"type": "tool", "name": tool_name, "arguments": arguments}

                sequence = [
                    tool("read_file", {"path": "exercise.py"}),
                    tool("read_file", {"path": "test_exercise.py"}),
                    tool(
                        "run_command",
                        {"program": "python", "args": ["test_exercise.py"], "cwd": "."},
                    ),
                    tool(
                        "replace_text", {"path": "exercise.py", "old": starter, "new": replacement}
                    ),
                    tool(
                        "run_command",
                        {"program": "python", "args": ["test_exercise.py"], "cwd": "."},
                    ),
                    tool("verify_changes", {"paths": ["exercise.py"]}),
                    {"type": "final", "content": final},
                ]

                class Teacher:
                    index = 0

                    async def complete(
                        self,
                        messages,
                        sequence=sequence,
                        language=language,
                        name=name,
                        prompt=prompt,
                    ):
                        action = json.dumps(sequence[self.index], ensure_ascii=False)
                        row = {
                            "id": f"verified-{language}-{name}-{self.index}",
                            "task": prompt,
                            "messages": json.loads(json.dumps(messages))
                            + [{"role": "assistant", "content": action}],
                            "category": "verified_coding_trajectory",
                            "human_approval": False,
                            "training_authorization": "explicit_user_request_2026-09-08",
                            "provenance": (
                                "Manual teacher actions; tool observations executed locally; not a"
                                " live-model score"
                            ),
                        }
                        action_conversation(row)
                        additions.append(row)
                        self.index += 1
                        return action

                agent = Agent(Teacher(), WorkspaceTools(root), MemoryStore(root / "memory.db"), 8)
                result = await agent.run(prompt, retain_memory=False)
                commands = [step for step in result.tool_trace if step["tool"] == "run_command"]
                assert result.status == "completed"
                assert commands[0]["exit_code"] != 0 and commands[1]["exit_code"] == 0
                assert "NotImplementedError" in json.dumps(commands[0]), commands[0]
                assert result.tool_trace[-1]["verification_status"] == "passed"
                evidence.append(
                    {
                        "case": f"{language}-{name}",
                        "status": result.status,
                        "trace": result.tool_trace,
                    }
                )
    OUTPUT.mkdir(parents=True)
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in retained + additions)
    (OUTPUT / "train.jsonl").write_text(payload, encoding="utf-8")
    (OUTPUT / "execution-evidence.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf-8"
    )
    manifest = {
        "dataset_version": OUTPUT.name,
        "counts": {"train": len(retained) + len(additions)},
        "retained_records": len(retained),
        "new_records": len(additions),
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": "explicit_user_request_2026-09-08",
        "status": "draft_requires_token_length_and_overlap_audit",
        "sha256": {"train.jsonl": hashlib.sha256(payload.encode()).hexdigest()},
        "new_target_actions": dict(
            Counter(
                json.loads(row["messages"][-1]["content"]).get("name", "final") for row in additions
            )
        ),
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    asyncio.run(build())
