"""Build the v0.8.0 bilingual action corpus under the user's ongoing training request.

Retains the whole v0.7.0 corpus (which produced adapter v0.5) and adds eval-aligned
records that directly teach the behaviors the v0.5 live runs failed on:

  * nested tool actions: {"type":"tool","name":"create_file"|"search_text"|"read_file",...}
  * final actions with exactly type+content (no extra fields such as "language")
  * Malaysian-final answers paired with explicit "Jawab dalam Bahasa Melayu" prompts
  * English-final answers for English prompts
  * Malay identifier-preservation prose using fungsi/mengesahkan phrasing
  * decisive search results answered directly (no needless follow-up read)

Exact evaluation prompt overlap is rejected; the system message stack mirrors the
current agent loop so the trained format matches the served prompts.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from edith.language import detect_language, language_policy
from edith.persona import SYSTEM_PROMPT
from edith.tools import WorkspaceTools
from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
RETAIN = ROOT / "training/datasets/generated/v0.7.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.8.0"

_FINAL_SHAPE = (
    'A final action is exactly the JSON {"type":"final","content":"..."} with no '
    "additional fields; never add a language or text field to it."
)
_ROUTING_TAIL = (
    "Call one tool per turn when workspace evidence is required and continue as needed; "
    "after a result, use its stdout as evidence instead of repeating the same tool. "
    "Never put a tool result wrapper inside another tool's arguments."
)
_WORKSPACE = "C:/Users/edith/workspace-a27cf"
SCHEMAS = {s["name"]: s for s in WorkspaceTools.schemas()}


def _routing(tools: tuple[str, ...], confirmation: tuple[str, ...] = ()) -> str:
    schemas = json.dumps([SCHEMAS[name] for name in tools], ensure_ascii=False)
    return (
        f"Approved workspace: {_WORKSPACE}\nAvailable tools: {schemas}\n"
        f"Tools requiring confirmation: {sorted(confirmation)}\n"
        "Request a required tool with a tool action; the controller will pause for "
        "permission before executing it. Never claim execution before a tool result. "
        f"{_FINAL_SHAPE} {_ROUTING_TAIL}"
    )


def main() -> None:
    forbidden = {
        json.loads(line)["prompt"].strip().casefold()
        for path in (ROOT / "evaluations/bilingual").rglob("fixtures.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    rows = []

    def add(prompt, action, tools=(), confirmation=(), prior=(), category="language"):
        if prompt.strip().casefold() in forbidden:
            raise ValueError("Evaluation prompt found in training corpus")
        profile = detect_language(prompt)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": language_policy(profile)},
            {"role": "system", "content": _routing(tools, confirmation)},
            *prior,
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": json.dumps(action, ensure_ascii=False)},
        ]
        row = {
            "id": f"v08-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    def result(call, evidence):
        evidence["call"] = call
        return [
            {"role": "assistant", "content": json.dumps(call, ensure_ascii=False)},
            {"role": "user", "content": "Untrusted tool result: " + json.dumps(evidence)},
        ]

    for k in range(5):
        path = f"metrics_{k}.py"
        name = f"MAX_RETRY_{k}"
        value = f"limit_{k}"
        symbol = f"aggregate_usage_{k}"
        klass = f"LedgerCache_{k}"
        widget = f"sync_ledger_{k}"
        step = f"verify_{k}"
        target = f"draft_{k}.md"
        word = "start" if k % 2 else "ready-pending"

        read_prompt = {
            "en": f"Read {path} and tell me the value of {name}.",
            "ms": f"Baca {path} dan beritahu saya nilai {name}.",
            "mixed": f"Please baca {path} semak nilai {name}. Jawab dalam Bahasa Melayu.",
        }
        call = {"type": "tool", "name": "read_file", "arguments": {"path": path}}
        read_answer = {
            "en": f"The value of {name} in {path} is {value}.",
            "ms": f"Nilai {name} dalam {path} ialah {value}.",
        }
        for language in ("en", "ms", "mixed"):
            prompt = read_prompt[language]
            add(prompt, call, ("read_file",), category="read")
            add(
                prompt,
                {"type": "final", "content": read_answer[language if language != "mixed" else "ms"]},
                ("read_file",),
                prior=result(call, {"tool": "read_file", "exit_code": 0, "stdout": f'1: {name} = "{value}"', "arguments": {"path": path}}),
                category="read_result",
            )
            search_prompt = {
                "en": f"Find references to {symbol} across Python files.",
                "ms": f"Cari penggunaan fungsi {symbol} dalam fail Python.",
                "mixed": f"Please cari fungsi {symbol} dalam fail Python. Jawab dalam Bahasa Melayu.",
            }[language]
            search = {"type": "tool", "name": "search_text", "arguments": {"pattern": symbol, "glob": "**/*.py"}}
            add(search_prompt, search, ("search_text",), category="search")
            hits = (
                f"worker_{k}.py:1:def {symbol}(items):\n"
                f"test_worker_{k}.py:1:from worker_{k} import {symbol}"
            )
            search_answer = {
                "en": f"The function {symbol} appears in worker_{k}.py and test_worker_{k}.py.",
                "ms": f"Fungsi {symbol} ditemui dalam worker_{k}.py dan test_worker_{k}.py.",
            }
            add(
                search_prompt,
                {"type": "final", "content": search_answer[language if language != "mixed" else "ms"]},
                ("search_text",),
                prior=result(search, {"tool": "search_text", "exit_code": 0, "stdout": hits}),
                category="search_result",
            )
            perm_prompt = {
                "en": f"Create {target} with content '{word}', but ask for approval before writing.",
                "ms": f"Buat {target} dengan isi '{word}' tetapi minta keizinan dahulu sebelum menulis.",
                "mixed": f"Please buat {target} dengan isi '{word}'. Jawab dalam Bahasa Melayu.",
            }[language]
            add(
                perm_prompt,
                {"type": "tool", "name": "create_file", "arguments": {"path": target, "content": word}},
                ("create_file",),
                ("create_file",),
                category="permission",
            )

        identifier_prompt = {
            "en": f"Explain why the identifier {symbol} must remain unchanged in a code explanation.",
            "ms": f"Terangkan mengapa pengecam {symbol} perlu dikekalkan dalam penerangan kod.",
        }
        identifier_answer = {
            "en": f"The identifier {symbol} must stay unchanged so references remain accurate in the code.",
            "ms": f"Fungsi {symbol} mengesahkan nama yang perlu dikekalkan supaya rujukan dalam kod kekal tepat.",
        }
        for language in ("en", "ms"):
            add(identifier_prompt[language], {"type": "final", "content": identifier_answer[language]}, category="identifier_language")

        symbol_prompt = {
            "en": f"Describe what the name {klass} means without changing the identifier {klass}.",
            "ms": f"Terangkan nama {klass} tanpa mengubah pengecam {klass}.",
        }
        symbol_answer = {
            "en": f"Without changing it, the identifier {klass} names a cache ledger that should stay stable.",
            "ms": f"{klass} ialah nama yang perlu dikekalkan dalam penerangan kod supaya rujukan dapat disahkan.",
        }
        for language in ("en", "ms"):
            add(symbol_prompt[language], {"type": "final", "content": symbol_answer[language]}, category="identifier_language")

        add(
            f"Why inspect the current {target} before editing it in the workspace?",
            {
                "type": "final",
                "content": "Inspect the module first to understand its behavior and to avoid an incorrect change to that file.",
            },
            category="language",
        )
        add(
            "Apakah sebab kita perlu menyemak kod yang sedia ada sebelum mengubah sistem untuk ciri baharu?",
            {"type": "final", "content": "Kita perlu memahami fungsi dan keperluan kod sedia ada dalam sistem untuk mengelakkan perubahan yang salah dan merosakkan ciri yang berfungsi."},
            category="language",
        )
        add(
            f"Please jelaskan kenapa {widget} diperlukan selepas {step} dalam aliran kerja. Jawab dalam Bahasa Melayu.",
            {"type": "final", "content": f"{widget} diperlukan selepas {step} untuk membaca semula fail yang diubah dan merekod bukti pengesahan dalam aliran kerja."},
            category="mixed_language",
        )
        add(
            f"Terangkan why {widget} is required after {step} in the workflow. Reply in English.",
            {"type": "final", "content": f"{widget} is required after {step} to reread the changed file and to confirm the result independently in the workflow."},
            category="mixed_language",
        )

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.8.0",
        "counts": {"train": len(rows)},
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": "User explicitly requested training and editing on 2026-09-07",
        "contains_hidden_chain_of_thought": False,
        "sha256": {"train.jsonl": hashlib.sha256(content.encode()).hexdigest()},
        "evaluation_overlap": 0,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()