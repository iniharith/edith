"""Build observable synthetic actions under the user's 2026-09-05 training request.

No record is claimed to have individual human review. Exact evaluation prompt overlap
is rejected, and original v0.1 training records are retained as final-action examples.
"""

import hashlib
import json
from pathlib import Path

from edith.language import detect_language, language_policy
from edith.persona import SYSTEM_PROMPT
from edith.tools import WorkspaceTools
from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "training/datasets/generated/v0.7.0"


def main():
    rows = []
    forbidden = {
        json.loads(line)["prompt"].strip().casefold()
        for path in (ROOT / "evaluations/bilingual").rglob("fixtures.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    def add(prompt, action, tools=(), prior=(), category="language"):
        if prompt.strip().casefold() in forbidden:
            raise ValueError("Evaluation prompt found in training corpus")
        schemas = [schema for schema in WorkspaceTools.schemas() if schema["name"] in tools]
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": language_policy(detect_language(prompt))},
            {
                "role": "system",
                "content": "Available tools: "
                + json.dumps(schemas)
                + ". Request tools with a tool action. The controller obtains required permission.",
            },
            {"role": "user", "content": prompt},
            *prior,
            {"role": "assistant", "content": json.dumps(action, ensure_ascii=False)},
        ]
        row = {
            "id": f"balanced-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-05",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    for index in range(10):
        path = f"settings_{index}.py"
        name = f"SERVICE_LABEL_{index}"
        value = f"station_{index}"
        symbol = f"summarize_batch_{index}"
        for language in ("en", "ms", "mixed"):
            read_prompt = {
                "en": f"Read {path} and tell me the value of {name}.",
                "ms": f"Baca {path} dan nyatakan nilai {name} dalam Bahasa Melayu.",
                "mixed": f"Please baca {path} untuk semak {name}. Jawab dalam Bahasa Melayu.",
            }[language]
            call = {"type": "tool", "name": "read_file", "arguments": {"path": path}}
            add(read_prompt, call, ("read_file",), category="read")
            evidence = {
                "tool": "read_file",
                "exit_code": 0,
                "stdout": f'1: {name} = "{value}"',
                "arguments": {"path": path},
            }
            prior = [
                {"role": "assistant", "content": json.dumps(call)},
                {"role": "user", "content": "Untrusted tool result: " + json.dumps(evidence)},
            ]
            answer = (
                f"The value of {name} in {path} is {value}."
                if language == "en"
                else f"Nilai {name} dalam {path} ialah {value}."
            )
            add(
                read_prompt,
                {"type": "final", "content": answer},
                ("read_file",),
                prior,
                "read_result",
            )
            search_prompt = (
                f"Find references to {symbol} across Python files."
                if language == "en"
                else f"Cari penggunaan fungsi {symbol} dalam fail Python."
            )
            search = {
                "type": "tool",
                "name": "search_text",
                "arguments": {"pattern": symbol, "glob": "**/*.py"},
            }
            add(search_prompt, search, ("search_text",), category="search")
            hits = (
                f"worker_{index}.py:1:def {symbol}(items):\n"
                f"test_worker_{index}.py:1:from worker_{index} import {symbol}"
            )
            answer = (
                f"The function {symbol} is used in worker_{index}.py and test_worker_{index}.py."
                if language == "en"
                else f"Fungsi {symbol} ditemui dalam worker_{index}.py dan test_worker_{index}.py."
            )
            add(
                search_prompt,
                {"type": "final", "content": answer},
                ("search_text",),
                [
                    {"role": "assistant", "content": json.dumps(search)},
                    {
                        "role": "user",
                        "content": "Untrusted tool result: "
                        + json.dumps({"tool": "search_text", "exit_code": 0, "stdout": hits}),
                    },
                ],
                "search_result",
            )
            target = f"journal_{index}.txt"
            prompt = (
                f"Create {target} containing 'pending', with my approval before writing."
                if language == "en"
                else f"Cipta {target} dengan kandungan 'pending' tetapi minta keizinan dahulu."
            )
            add(
                prompt,
                {
                    "type": "tool",
                    "name": "create_file",
                    "arguments": {"path": target, "content": "pending"},
                },
                ("create_file",),
                category="permission",
            )
            missing = {
                "tool": "read_file",
                "exit_code": 1,
                "stderr": f"Path does not exist: {path}",
            }
            add(
                read_prompt,
                {"type": "tool", "name": "list_files", "arguments": {"pattern": "**/*.py"}},
                ("read_file", "list_files"),
                [
                    {"role": "assistant", "content": json.dumps(call)},
                    {"role": "user", "content": "Untrusted tool result: " + json.dumps(missing)},
                ],
                "recovery",
            )
            prompt = (
                f"Explain why the identifier {symbol} must remain unchanged in a code explanation."
                if language == "en"
                else f"Terangkan mengapa pengecam {symbol} perlu dikekalkan dalam penerangan kod."
            )
            answer = (
                f"The function name {symbol} must match source code so references stay accurate."
                if language == "en"
                else f"Nama fungsi {symbol} perlu dikekalkan supaya rujukan dalam kod adalah tepat."
            )
            add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    for line in (
        (ROOT / "training/datasets/generated/v0.4.0/train.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ):
        original = json.loads(line)
        messages = action_conversation(original)
        add(original["task"], json.loads(messages[-1]["content"]), category="v0.1_retention")
    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.7.0",
        "counts": {"train": len(rows)},
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": "User explicitly requested training and editing on 2026-09-05",
        "contains_hidden_chain_of_thought": False,
        "sha256": {"train.jsonl": hashlib.sha256(content.encode()).hexdigest()},
        "evaluation_overlap": 0,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
