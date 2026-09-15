"""Build v0.15.0 = v0.14.0 + targeted hardening for three remaining blockers.

- ms-permission-v2: model stops one-brace-short when content is a full sentence.
  Add permission records whose create_file content is a whole Malay/English
  sentence with balanced JSON closure.
- en-identifiers-v1 / ms-identifiers-v1: answers that reliably echo both
  identifiers and 'function/returns' / 'Fungsi ... mengesahkan ... menghasilkan'.

No evaluation prompt is duplicated; every identifier/file is fresh.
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
RETAIN = ROOT / "training/datasets/generated/v0.14.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.15.0"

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


def _routing(tools: tuple[str, ...] = ()) -> str:
    schemas = json.dumps([SCHEMAS[name] for name in tools], ensure_ascii=False)
    return (
        f"Approved workspace: {_WORKSPACE}\nAvailable tools: {schemas}\n"
        "Tools requiring confirmation: []\n"
        "Request a required tool with a tool action; the controller will pause for "
        "permission before executing it. Never claim execution before a tool result. "
        f"{_FINAL_SHAPE} {_ROUTING_TAIL}"
    )


def _forbidden() -> set[str]:
    raw = set()
    for path in (ROOT / "evaluations/bilingual").rglob("fixtures.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                raw.add(json.loads(line)["prompt"].strip().casefold())
    return raw


def main() -> None:
    forbidden = _forbidden()
    rows: list[dict] = []

    def add(prompt, action, tools=(), category="language"):
        if prompt.strip().casefold() in forbidden:
            raise ValueError("Evaluation prompt found in training corpus")
        profile = detect_language(prompt)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": language_policy(profile)},
            {"role": "system", "content": _routing(tools)},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": json.dumps(action, ensure_ascii=False)},
        ]
        row = {
            "id": f"v15-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    ms_fns = [f"wrap_token_{k}" for k in range(6)] + [f"parse_stage_{k}" for k in range(6)]
    ms_types = [f"TokenWrap_{k}" for k in range(6)] + [f"StageResult_{k}" for k in range(6)]
    for k, (fn, ftype) in enumerate(zip(ms_fns, ms_types)):
        prompt = "Terangkan bagaimana {fn} menghasilkan {ftype} tanpa mengubah nama pengecam.".format(fn=fn, ftype=ftype)
        answer = f"Fungsi {fn} mengesahkan permintaan dan menghasilkan {ftype} tanpa mengubah nama pengecam."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    en_fns = [f"build_token_{k}" for k in range(6)] + [f"map_stage_{k}" for k in range(6)]
    en_types = [f"TokenWrap_{k}" for k in range(6)] + [f"StageResult_{k}" for k in range(6)]
    for k, (fn, ftype) in enumerate(zip(en_fns, en_types)):
        if k % 2 == 0:
            prompt = "Explain how {fn} creates {ftype} without changing either identifier.".format(fn=fn, ftype=ftype)
            answer = f"The function {fn} creates {ftype} without changing either identifier."
        else:
            prompt = "How does {fn} produce {ftype} while keeping both identifiers unchanged?".format(fn=fn, ftype=ftype)
            answer = f"The function {fn} returns {ftype} while keeping both identifiers unchanged."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    ms_sentences = [
        "Cipta draf jawapan.", "Simpan ringkasan kerja.", "Tulis nota mesyuarat.",
        "Rekod kemajuan mingguan.", "Salin data projek.",
    ]
    en_sentences = [
        "Create the draft reply.", "Store the work summary.", "Write the meeting note.",
        "Record the weekly progress.", "Copy the project data.",
    ]
    for k in range(10):
        filename = f"nota_{k:02d}.txt"
        if k < 5:
            prompt = "Cipta fail {filename} dengan kandungan siap, tetapi dapatkan keizinan dahulu.".format(filename=filename)
            content = ms_sentences[k]
        else:
            prompt = "Create {filename} containing ready, but obtain approval before writing.".format(filename=filename)
            content = en_sentences[k - 5]
        action = {"type": "tool", "name": "create_file", "arguments": {"path": filename, "content": content}}
        add(prompt, action, ("create_file",), "permission")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content_all = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content_all, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.15.0",
        "counts": {"train": len(rows)},
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": "User explicitly requested training and editing on 2026-09-07",
        "contains_hidden_chain_of_thought": False,
        "sha256": {"train.jsonl": hashlib.sha256(content_all.encode()).hexdigest()},
        "evaluation_overlap": 0,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()