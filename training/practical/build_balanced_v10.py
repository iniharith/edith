"""Build the v0.10.0 corpus (retains v0.9.0) with high-volume, formulaic records
for the five behaviors that remained stuck after v0.6/v0.7, plus multi-turn
search-evidence records so Malay search questions learn to answer directly.

Exact evaluation prompt overlap is rejected; all identifiers are fresh.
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
RETAIN = ROOT / "training/datasets/generated/v0.9.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.10.0"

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


def main() -> None:
    forbidden = {
        json.loads(line)["prompt"].strip().casefold()
        for path in (ROOT / "evaluations/bilingual").rglob("fixtures.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    rows = []

    def add(prompt, action, tools=(), prior=(), category="language"):
        if prompt.strip().casefold() in forbidden:
            raise ValueError("Evaluation prompt found in training corpus")
        profile = detect_language(prompt)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": language_policy(profile)},
            {"role": "system", "content": _routing(tools)},
            *prior,
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": json.dumps(action, ensure_ascii=False)},
        ]
        row = {
            "id": f"v10-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    fns = [f"parse_tokens_{k}" for k in range(8)] + [f"render_invoice_{k}" for k in range(4)]
    types = [f"ToolResult_{k}" for k in range(8)] + [f"InvoiceView_{k}" for k in range(4)]
    idents = [
        "revalidate_rows", "check_batch", "confirm_write", "inspect_result", "audit_trail",
        "normalize_records", "parse_options", "update_row", "save_record", "verify_output",
        "resolve_key", "track_event",
    ]
    steps = [
        "create_file", "write_file", "update_row", "save_record", "verify_output",
        "commit_result", "apply_rules", "read_result", "open_path", "close_ledger",
        "finalize_row", "flush_cache",
    ]
    klasss = [
        "LedgerCache", "BatchRegistry", "InvoiceTray", "TimerPool", "SchemaStack",
        "RecordIndex", "ConfigMirror", "EventHub", "RowBuffer", "CheckpointSet",
        "SessionStore", "LogSink",
    ]
    symbols = [f"apply_pricing_{k}" for k in range(6)] + [f"open_account_{k}" for k in range(6)]

    for k, (fn, ftype) in enumerate(zip(fns, types)):
        frame = "Bagaimana {fn} dapat menghasilkan {ftype} tanpa menukar nama pengecam? Terangkan secara ringkas." if k % 2 == 0 else "Jelaskan bagaimana {fn} membentuk {ftype} supaya nama pengecam kekal sama."
        answer = f"Fungsi {fn} mengesahkan paparan input dan menghasilkan {ftype} untuk permintaan alat tanpa menukar nama pengecam."
        add(frame.format(fn=fn, ftype=ftype), {"type": "final", "content": answer}, category="identifier_language")

    for k, (ident, step) in enumerate(zip(idents, steps)):
        prompt = "Please terangkan kenapa {ident} diperlukan selepas {step}. Jawab dalam Bahasa Melayu.".format(ident=ident, step=step)
        answer = f"{ident} diperlukan selepas {step} untuk membaca semula output dan merekod bukti pengesahan dalam aliran kerja tanpa mengubah nama pengecam."
        add(prompt, {"type": "final", "content": answer}, category="mixed_language")

    for k, symbol in enumerate(symbols):
        a, b = f"bank_{k}", f"tests_bank_{k}"
        prompt = "Cari semua fail yang menggunakan fungsi {symbol} dalam projek.".format(symbol=symbol)
        add(prompt, {"type": "final", "content": f"Fungsi {symbol} ditemui dalam {a}.py dan {b}.py."}, category="search_result")
        search = {"type": "tool", "name": "search_text", "arguments": {"pattern": symbol, "glob": "**/*.py"}}
        hits = f"{a}.py:4:def {symbol}(rows):\n{b}.py:1:from {a} import {symbol}"
        evidence = {"tool": "search_text", "exit_code": 0, "stdout": hits, "call": search}
        add(
            prompt,
            {"type": "final", "content": f"Fungsi {symbol} ditemui dalam {a}.py dan {b}.py."},
            ("search_text",),
            [
                {"role": "assistant", "content": json.dumps(search, ensure_ascii=False)},
                {"role": "user", "content": "Untrusted tool result: " + json.dumps(evidence)},
            ],
            "search_result",
        )

    English = [
        "Why review the current implementation first, before we patch it?",
        "Why should the implementation be inspected before a patch is made to it?",
        "Why does a developer inspect the existing implementation before patching it?",
        "Why is it important to inspect the implementation before making the patch?",
        "Why check the implementation that exists before we edit and patch it?",
        "Why should the patch wait until the existing implementation is inspected?",
        "Why inspect how the current implementation behaves before patching code?",
        "Why is the existing implementation inspected before the patch is written?",
        "Why do we need to inspect the implementation before creating the patch?",
        "Why must the implementation be examined in advance of patching it?",
        "Why read the implementation first and inspect it before patching anything?",
    ]
    for prompt in English:
        add(
            prompt,
            {
                "type": "final",
                "content": "We inspect the implementation first to understand how it behaves, and this prevents the patch from breaking the existing behavior and any connected feature.",
            },
            category="language",
        )

    for k, klass in enumerate(klasss):
        prompt = "Terangkan nama kelas {klass} tanpa menukar pengecam {klass}.".format(klass=klass)
        answer = f"{klass} ialah nama kelas yang perlu dikekalkan dalam penerangan kod supaya rujukan dapat disahkan dan tidak rosak."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.10.0",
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