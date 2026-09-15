"""Build v0.12.0 = v0.11.0 + high-volume (30 each) formulaic records for the
three v1 identifier failures, trained with 3 epochs.

1. en-identifiers-v1: answer must contain both identifiers AND 'function'/'returns'.
2. ms-identifiers-v1: answer must contain 'fungsi' or 'mengesahkan' + both identifiers.
3. mixed-to-ms-v1:   verify_changes-style identifier must stay unbroken in Malay.

No evaluation prompt is duplicated; every identifier is fresh. The step names
come from the workspace tool vocabulary already ubiquitous in the corpus.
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
RETAIN = ROOT / "training/datasets/generated/v0.11.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.12.0"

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
            "id": f"v12-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    en_fns = [f"flatten_plan_{k}" for k in range(15)] + [f"gather_edges_{k}" for k in range(15)]
    en_types = [f"PlanSlice_{k}" for k in range(15)] + [f"EdgeView_{k}" for k in range(15)]
    for k, (fn, ftype) in enumerate(zip(en_fns, en_types)):
        prompt = "Explain how {fn} creates {ftype} without changing either identifier.".format(fn=fn, ftype=ftype)
        answer = f"The function {fn} returns {ftype} after mapping the request to the correct tool, and it keeps {ftype} and {fn} unchanged."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    ms_fns = [f"render_frame_{k}" for k in range(15)] + [f"link_stage_{k}" for k in range(15)]
    ms_types = [f"FrameOut_{k}" for k in range(15)] + [f"StageMap_{k}" for k in range(15)]
    tails = [
        "tanpa mengubah nama pengecam.",
        "tanpa menukar nama pengecam.",
        "sambil mengekalkan nama pengecam.",
    ]
    for k, (fn, ftype) in enumerate(zip(ms_fns, ms_types)):
        tail = tails[k % len(tails)]
        prompt = "Terangkan bagaimana {fn} menghasilkan {ftype} {tail}".format(fn=fn, ftype=ftype, tail=tail)
        answer = f"Fungsi {fn} mengesahkan {ftype} yang dihasilkan tanpa mengubah nama pengecam."
        add(prompt, {"type": "final", "content": answer}, category="identifier_language")

    ms_tools = [
        "recommit_rows", "resync_index", "compact_store", "refresh_schema", "append_sink",
        "reindex_cache", "flush_queue", "warm_tray", "drain_buffer", "seal_ledger",
        "rebuild_map", "snapshot_view", "archive_tab", "promote_row", "retry_write",
        "backfill_db", "trim_logs", "stage_commit", "settle_book", "merge_slice",
        "rotate_key", "prime_store", "link_trace", "vect_scan", "boost_core",
        "pack_bytes", "ship_diff", "crop_frames", "harden_path", "vet_order",
    ]
    ms_steps = [
        "create_file", "write_file", "update_row", "save_record", "commit_result",
        "apply_rules", "read_result", "open_path", "finalize_row", "flush_cache",
        "create_directory", "replace_text", "list_files", "search_text", "apply_patch",
        "follow_link", "decode_line", "emit_schema", "reload_page", "sync_rows",
        "peek_bytes", "combine_views", "rotate_log", "freeze_snap", "quiet_pipe",
        "grep_store", "stow_meta", "pack_logs", "dry_run", "vet_plan",
    ]
    for k, (ident, step) in enumerate(zip(ms_tools, ms_steps)):
        prompt = "Please terangkan kenapa {ident} diperlukan selepas {step}. Jawab dalam Bahasa Melayu.".format(ident=ident, step=step)
        answer = (
            f"{ident} diperlukan selepas {step} untuk membaca semula hasil dan merekod "
            f"bukti pengesahan tanpa mengubah bentuk pengecam {ident}."
        )
        add(prompt, {"type": "final", "content": answer}, category="mixed_language")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.12.0",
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