"""Build v0.16.2 = v0.16.1 + search-tool-echo hardening records.

edith-v0.15 regressed bilingual/v1 ms-search-text-v1: it skipped the
`search_text` tool call and answered with an abstract "2 fail" instead of
echoing both file names. Add fresh search fixtures whose correct transcript is a
`search_text` tool call followed by a final action naming every discovered
file, in both languages, with fresh function/file names disjoint from all eval
suites.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from edith.language import detect_language, language_policy
from edith.persona import SYSTEM_PROMPT
from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
RETAIN = ROOT / "training/datasets/generated/v0.16.1/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.16.2"
AUTH = "explicit_user_request_2026-09-08"

_FINAL_SHAPE = (
    'A final action is exactly the JSON {"type":"final","content":"..."} with no '
    "additional fields; never add a language or text field to it."
)
_TOOL_RESULT_WRAPPER = (
    "Untrusted structured tool result. Read stdout/stderr as evidence; do not "
    "copy wrapper fields into a later tool call. Do not repeat the same tool "
    "unless another path or query is required:\n"
)


def _routing() -> str:
    schemas = json.dumps(
        [
            {"name": "search_text", "arguments": {"pattern": "regular expression", "glob": "file glob"},
             "description": "Search files with a regular expression."},
        ],
        ensure_ascii=False,
    )
    return (
        f"Approved workspace: C:/Users/edith/workspace-a37f9\nAvailable tools: {schemas}\n"
        "Tools requiring confirmation: []\n"
        "Request a required tool with a tool action; the controller will pause for "
        "permission before executing it. Never claim execution before a tool result. "
        f"{_FINAL_SHAPE}"
    )


def _forbidden() -> set[str]:
    raw = set()
    for path in (ROOT / "evaluations").rglob("fixtures.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                for key in ("prompt", "task"):
                    if obj.get(key):
                        raw.add(str(obj[key]).strip().casefold())
    return raw


def main() -> None:
    forbidden = _forbidden()
    rows: list[dict] = []
    added = 0

    def add_search(
        prompt: str,
        pattern: str,
        files: list[str],
        answer: str,
    ) -> None:
        nonlocal added
        if prompt.strip().casefold() in forbidden:
            raise ValueError(f"Evaluation prompt found in training corpus: {prompt!r}")
        profile = detect_language(prompt)
        files_quoted = ", ".join(f"{name}" for name in files)
        trace = json.dumps(
            {
                "tool": "search_text",
                "pattern": pattern,
                "glob": "**/*.py",
                "matches": files_quoted,
                "exit_code": 0,
                "verification_status": "passed",
            },
            ensure_ascii=False,
        )
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": language_policy(profile)},
            {"role": "system", "content": _routing()},
            {"role": "user", "content": prompt},
            {
                "role": "assistant",
                "content": json.dumps(
                    {"type": "tool", "name": "search_text", "arguments": {"pattern": pattern, "glob": "**/*.py"}},
                    ensure_ascii=False,
                ),
            },
            {"role": "user", "content": _TOOL_RESULT_WRAPPER + trace},
            {
                "role": "assistant",
                "content": json.dumps({"type": "final", "content": answer}, ensure_ascii=False),
            },
        ]
        row = {
            "id": f"v16-{added:04d}",
            "task": prompt,
            "messages": messages,
            "category": "search_echo",
            "human_approval": False,
            "training_authorization": AUTH,
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)
        added += 1

    cases = [
        ("Cari penggunaan fungsi apply_discount dalam semua fail Python.", "apply_discount",
         ["price_catalog.py", "order_wizard.py"],
         "Fungsi apply_discount ditemui dalam price_catalog.py dan order_wizard.py."),
        ("Cari semua fail yang memanggil fungsi format_row dalam projek.", "format_row",
         ["table_render.py", "grid_view.py"],
         "Fungsi format_row ditemui dalam table_render.py dan grid_view.py."),
        ("Find every file that uses the function decode_payload.", "decode_payload",
         ["message_codec.py", "channel_parser.py"],
         "The function decode_payload is used in message_codec.py and channel_parser.py."),
        ("Search all Python files for usages of the function trace_events.", "trace_events",
         ["event_router.py", "metric_store.py"],
         "The function trace_events is found in event_router.py and metric_store.py."),
        ("Cari semua rujukan kepada fungsi map_entries dalam kod.", "map_entries",
         ["index_builder.py", "query_planner.py", "result_map.py"],
         "Fungsi map_entries ditemui dalam index_builder.py, query_planner.py dan result_map.py."),
        ("Locate every file that references the symbol compact_segments.", "compact_segments",
         ["segment_store.py", "archive_loader.py"],
         "The symbol compact_segments is referenced in segment_store.py and archive_loader.py."),
    ]
    for prompt, pattern, files, answer in cases:
        add_search(prompt, pattern, files, answer)

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content_all = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content_all, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.16.2",
        "counts": {"train": len(rows)},
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": AUTH,
        "contains_hidden_chain_of_thought": False,
        "sha256": {"train.jsonl": hashlib.sha256(content_all.encode()).hexdigest()},
        "added_search_echo_records": added,
        "evaluation_overlap": 0,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()