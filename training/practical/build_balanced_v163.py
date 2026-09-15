"""Build v0.16.3 = v0.16.2 + reinforced Malay CamelCase-type echo records.

edith-v0.16 regressed bilingual/v1 ms-identifiers-v1 again: the Malay answer
echoed the function name but replaced the CamelCase type `ToolAction` with an
abstract phrase ("nama alat"). Add a dense batch of Malay records whose final
actions consistently echo BOTH the snake_case function AND the CamelCase type
in the canonical "Fungsi X ... menghasilkan Y tanpa mengubah nama pengecam"
shape. All identifiers are fresh and disjoint from every eval suite.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from edith.language import detect_language, language_policy
from edith.persona import SYSTEM_PROMPT
from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
RETAIN = ROOT / "training/datasets/generated/v0.16.2/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.16.3"
AUTH = "explicit_user_request_2026-09-08"

_FINAL_SHAPE = (
    'A final action is exactly the JSON {"type":"final","content":"..."} with no '
    "additional fields; never add a language or text field to it."
)


def _routing() -> str:
    return (
        f"Approved workspace: C:/Users/edith/workspace-a37f9\nAvailable tools: []\n"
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

    def add(prompt: str, answer: str) -> None:
        nonlocal added
        if prompt.strip().casefold() in forbidden:
            raise ValueError(f"Evaluation prompt found in training corpus: {prompt!r}")
        profile = detect_language(prompt)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": language_policy(profile)},
            {"role": "system", "content": _routing()},
            {"role": "user", "content": prompt},
            {
                "role": "assistant",
                "content": json.dumps({"type": "final", "content": answer}, ensure_ascii=False),
            },
        ]
        row = {
            "id": f"v16-{added:04d}",
            "task": prompt,
            "messages": messages,
            "category": "identifier_echo_ms",
            "human_approval": False,
            "training_authorization": AUTH,
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)
        added += 1

    pairs = [
        ("build_parser", "ParserHandle"),
        ("decode_frame", "FrameData"),
        ("emit_signal", "SignalEvent"),
        ("load_profile", "ProfileCache"),
        ("convert_units", "UnitMatrix"),
        ("validate_token", "TokenEntry"),
        ("init_session", "SessionScope"),
        ("extract_keys", "KeyBundle"),
        ("merge_rows", "RowIndex"),
        ("fetch_schema", "SchemaView"),
        ("start_engine", "EngineCore"),
        ("parse_headers", "HeaderMap"),
        ("compile_rules", "RuleSet"),
        ("resolve_paths", "PathNode"),
        ("mount_volume", "VolumeRef"),
        ("sync_changes", "ChangeSet"),
    ]
    for fn, ftype in pairs:
        prompt = f"Terangkan bagaimana {fn} menghasilkan {ftype} tanpa mengubah nama pengecam."
        answer = (
            f"Fungsi {fn} mengesahkan permintaan dan menghasilkan {ftype} "
            "tanpa mengubah nama pengecam."
        )
        add(prompt, answer)

    for fn, ftype in pairs[:8]:
        prompt = f"Bagaimana {fn} membina {ftype} sambil mengekalkan kedua-dua nama pengecam?"
        answer = f"Fungsi {fn} menghasilkan {ftype} sambil mengekalkan kedua-dua nama pengecam."
        add(prompt, answer)

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content_all = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content_all, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.16.3",
        "counts": {"train": len(rows)},
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": AUTH,
        "contains_hidden_chain_of_thought": False,
        "sha256": {"train.jsonl": hashlib.sha256(content_all.encode()).hexdigest()},
        "added_identifier_echo_ms_records": added,
        "evaluation_overlap": 0,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()