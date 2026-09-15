"""Build v0.16.1 = v0.16.0 + identifier-echo hardening records.

edith-v0.14 regressed on bilingual/v1 ms-identifiers-v1: it echoed
`parse_action` but dropped the paired type `ToolAction` (answered with abstract
"nama pengecam" text). Add fresh function/type pairs that exercise the exact
semantic shape (function produces a typed result, identifiers unchanged) in
both English and Malay, without ever duplicating an evaluation prompt.

Every identifier/task here is fresh and disjoint from all eval fixtures. Records
end with an assistant final action and are validated by action_conversation.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from edith.language import detect_language, language_policy
from edith.persona import SYSTEM_PROMPT
from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
RETAIN = ROOT / "training/datasets/generated/v0.16.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.16.1"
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

    def add(prompt: str, answer: str, category: str) -> None:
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
            "category": category,
            "human_approval": False,
            "training_authorization": AUTH,
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)
        added += 1

    pairs = [
        ("validate_request", "RequestEnvelope"),
        ("package_payload", "PacketWrapper"),
        ("resolve_alias", "AliasNode"),
        ("normalise_heading", "HeadingRow"),
        ("link_refs", "ReferenceGraph"),
        ("bundle_assets", "AssetBundle"),
        ("expand_tokens", "TokenStream"),
        ("coerce_types", "CoercedValue"),
        ("render_table", "TableRows"),
        ("flatten_nested", "NestedView"),
    ]

    for i, (fn, ftype) in enumerate(pairs):
        if i % 2 == 0:
            prompt = (
                f"Terangkan bagaimana {fn} menghasilkan {ftype} tanpa mengubah nama pengecam."
            )
            answer = (
                f"Fungsi {fn} mengesahkan permintaan dan menghasilkan {ftype} "
                "tanpa mengubah nama pengecam."
            )
        else:
            prompt = f"Explain how {fn} creates {ftype} without changing either identifier."
            answer = f"The function {fn} creates {ftype} without changing either identifier."
        add(prompt, answer, "identifier_echo")

    mixed = [
        (
            "Sila terangkan cara validate_request menghasilkan RequestEnvelope, reply in English.",
            "The function validate_request produces a RequestEnvelope without changing either identifier.",
            "en",
        ),
        (
            "Please explain how package_payload creates a PacketWrapper. Jawab dalam Bahasa Melayu.",
            "Fungsi package_payload menghasilkan PacketWrapper tanpa mengubah nama pengecam.",
            "ms",
        ),
        (
            "Terangkan bagaimana resolve_alias membina AliasNode tanpa mengubah nama pengecam.",
            "Fungsi resolve_alias menghasilkan AliasNode tanpa mengubah nama pengecam.",
            "ms",
        ),
        (
            "How does link_refs produce a ReferenceGraph while keeping both identifiers unchanged?",
            "The function link_refs produces a ReferenceGraph while keeping both identifiers unchanged.",
            "en",
        ),
    ]
    for prompt, answer, _lang in mixed:
        add(prompt, answer, "identifier_echo")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content_all = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content_all, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.16.1",
        "counts": {"train": len(rows)},
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": AUTH,
        "contains_hidden_chain_of_thought": False,
        "sha256": {"train.jsonl": hashlib.sha256(content_all.encode()).hexdigest()},
        "added_identifier_echo_records": added,
        "evaluation_overlap": 0,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()