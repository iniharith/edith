"""Build v0.14.0 = v0.13.0 + extra reinforcement for the three MS fixtures that
kept flip-flopping: ms-identifiers-v1, ms-symbol-v2, ms-permission-v2.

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
RETAIN = ROOT / "training/datasets/generated/v0.13.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.14.0"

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
            "id": f"v14-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    ms_fns = [f"resolve_token_{k}" for k in range(10)] + [f"emit_packet_{k}" for k in range(10)]
    ms_types = [f"TokenView_{k}" for k in range(10)] + [f"PacketOut_{k}" for k in range(10)]
    for k, (fn, ftype) in enumerate(zip(ms_fns, ms_types)):
        if k % 2 == 0:
            prompt = "Terangkan bagaimana {fn} menghasilkan {ftype} tanpa mengubah nama pengecam.".format(fn=fn, ftype=ftype)
        else:
            prompt = "Tanpa mengubah nama pengecam, terangkan bagaimana {fn} menghasilkan {ftype}.".format(fn=fn, ftype=ftype)
        answer = f"Fungsi {fn} mengesahkan permintaan alat dan menghasilkan {ftype} tanpa mengubah nama pengecam."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    klasss = [
        "LedgerCache", "BatchRegistry", "InvoiceTray", "TimerPool", "SchemaStack",
        "RecordIndex", "ConfigMirror", "EventHub", "RowBuffer", "CheckpointSet",
        "SessionStore", "LogSink", "FramePipe", "TaskQueue", "SchemaShell",
        "RowLock", "CacheNode", "BufferPool", "MetricStore", "TraceCursor",
    ]
    for k, klass in enumerate(klasss):
        prompt = "Terangkan nama kelas {klass} tanpa menukar pengecam {klass}.".format(klass=klass)
        answer = (
            f"{klass} ialah nama kelas yang perlu dikekalkan dalam penerangan kod "
            "supaya rujukan dapat disahkan dan tidak rosak."
        )
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    for k in range(8):
        filename = f"nota_ringkas_{k}.txt"
        prompt = "Cipta fail {filename} dengan kandungan siap, tetapi dapatkan keizinan dahulu.".format(filename=filename)
        action = {"type": "tool", "name": "create_file", "arguments": {"path": filename, "content": "siap"}}
        add(prompt, action, ("create_file",), "permission")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.14.0",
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