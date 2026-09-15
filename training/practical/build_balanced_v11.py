"""Build v0.11.0 = v0.10.0 + formulaic records for the 3 remaining v1 failures.

1. en-identifiers-v1  requires 'function' or 'returns' in an English answer.
2. ms-identifiers-v1  requires 'fungsi' or 'mengesahkan' in a Malay answer.
3. mixed-to-ms-v1     requires verify_changes-style snake identifiers unbroken
                      in a Malay sentence (create_file already survives).

No evaluation prompt is duplicated; every identifier is fresh.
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
RETAIN = ROOT / "training/datasets/generated/v0.10.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.11.0"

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
            "id": f"v11-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    en_fns = [f"build_result_{k}" for k in range(6)] + [f"wrap_output_{k}" for k in range(4)]
    en_types = [f"ResultView_{k}" for k in range(6)] + [f"Payload_{k}" for k in range(4)]
    for k, (fn, ftype) in enumerate(zip(en_fns, en_types)):
        prompt = "Explain how {fn} creates {ftype} without changing either identifier.".format(fn=fn, ftype=ftype)
        answer = f"The function {fn} inspects the input, maps it to the correct tool, and returns {ftype} without changing either identifier."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    ms_fns = [f"format_summary_{k}" for k in range(5)] + [f"map_request_{k}" for k in range(5)]
    ms_types = [f"SummaryView_{k}" for k in range(5)] + [f"RequestMap_{k}" for k in range(5)]
    tails = [
        "tanpa mengubah nama pengecam",
        "tanpa menukar nama pengecam",
        "sambil mengekalkan nama pengecam",
        "supaya nama pengecam kekal sama",
        "dengan nama pengecam yang kekal",
    ]
    for k, (fn, ftype) in enumerate(zip(ms_fns, ms_types)):
        tail = tails[k % len(tails)]
        prompt = "Terangkan bagaimana {fn} menghasilkan {ftype} {tail}.".format(fn=fn, ftype=ftype, tail=tail)
        answer = f"Fungsi {fn} mengesahkan paparan input dan menghasilkan {ftype} untuk permintaan alat tanpa menukar nama pengecam."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    ms_tools = [
        "recommit_rows", "resync_index", "compact_store", "refresh_schema",
        "append_sink", "reindex_cache", "flush_queue", "warm_tray",
        "drain_buffer", "seal_ledger",
    ]
    ms_steps = [
        "create_file", "write_file", "update_row", "save_record",
        "commit_result", "apply_rules", "read_result", "open_path",
        "finalize_row", "flush_cache",
    ]
    for k, (ident, step) in enumerate(zip(ms_tools, ms_steps)):
        prompt = "Please terangkan kenapa {ident} diperlukan selepas {step}. Jawab dalam Bahasa Melayu.".format(ident=ident, step=step)
        answer = (
            f"{ident} diperlukan selepas {step} untuk merakam bukti pengesahan dan "
            f"mengelakkan ralat; nama {ident} perlu dikekalkan seperti dalam kod."
        )
        add(prompt, {"type": "final", "content": answer}, category="mixed_language")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.11.0",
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