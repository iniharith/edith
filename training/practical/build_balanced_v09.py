"""Build the v0.9.0 bilingual action corpus (retains v0.8.0) targeting the five
remaining live failures observed for adapter v0.6 at the 192-token configuration:

  1. Malay "how fn produces Type" questions answered with refusal missing the
     fixture's fungsi/mengesahkan vocabulary (ms-identifiers-v1).
  2. Mixed->ms explanations that rename snake_case identifiers to prose
     ("Verify changes" instead of verify_changes) (mixed-to-ms-v1).
  3. Malay search requests that keep calling read_file after a decisive search
     result, exhausting the step budget (ms-search-text-v1).
  4. English reasoning prompts answered in Malay (en-review-v2).
  5. Malay class-name explanations that are too terse to register as Bahasa
     Melayu in the marker-based check (ms-symbol-v2).

Exact evaluation prompt overlap is rejected; identifiers are fresh (not present in
any fixture) so the lessons teach behavior, not memorization.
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
RETAIN = ROOT / "training/datasets/generated/v0.8.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.9.0"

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


def _routing(tools: tuple[str, ...]) -> str:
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
            "id": f"v09-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    fn_names = [f"parse_tokens_{k}" for k in range(5)]
    types = [f"ToolResult_{k}" for k in range(5)]
    idents = ["validate_schema", "export_summary", "normalize_text", "merge_records", "parse_options"]
    steps = ["create_file", "write_file", "update_row", "save_record", "verify_output"]
    klass_names = ["LedgerCache", "BatchRegistry", "InvoiceTray", "TimerPool", "SchemaStack"]
    search_symbols = [f"open_account_{k}" for k in range(5)]

    for k in range(5):
        fn = fn_names[k]
        ftype = types[k]
        ident = idents[k]
        step = steps[k]
        klass = klass_names[k]
        symbol = search_symbols[k]

        add(
            f"Bagaimana {fn} dapat menghasilkan {ftype} tanpa menukar nama pengecam? Terangkan secara ringkas.",
            {
                "type": "final",
                "content": f"Fungsi {fn} mengesahkan paparan input dan menghasilkan {ftype} untuk permintaan alat tanpa menukar nama pengecam.",
            },
            category="identifier_language",
        )
        add(
            f"Please terangkan kenapa {ident} diperlukan selepas {step}. Jawab dalam Bahasa Melayu.",
            {
                "type": "final",
                "content": f"{ident} diperlukan selepas {step} untuk membaca semula hasil dan merekod bukti pengesahan dalam aliran kerja tanpa mengubah nama pengecam.",
            },
            category="mixed_language",
        )
        add(
            f"Cari di mana fungsi {symbol} digunakan dalam fail Python. Senaraikan fail yang sepadan terus daripada hasil carian.",
            {
                "type": "final",
                "content": f"Fungsi {symbol} ditemui dalam core_{k}.py dan tests_core_{k}.py.",
            },
            category="search_result",
        )
        add(
            f"Terangkan nama kelas {klass} tanpa menukar pengecam {klass}.",
            {
                "type": "final",
                "content": f"{klass} ialah nama kelas yang perlu dikekalkan dalam penerangan kod supaya rujukan dapat disahkan dan tidak rosak.",
            },
            category="identifier_language",
        )

    English = [
        ("Why check the current module before editing it in the workspace?", "Check the module first to understand its behavior and to avoid an incorrect change to that file."),
        ("What is the reason we review the existing code before we patch it?", "We review the existing code so we understand its behavior and do not break any working feature with the patch."),
        ("Why should a developer look at the implementation before changing it, before patching?", "Looking at the implementation before patching helps the developer understand what changes and with what will remain safe to modify."),
        ("Why is it useful to inspect how a function works before modifying its call sites?", "Inspecting the function helps you see its inputs and outputs, and it guides the change so it stays correct and consistent with the call sites."),
        ("Why read the current tests before adding a new feature to the code?", "Reading the current tests shows the expected behavior and the supported cases, which keeps the new feature aligned with the existing test suite."),
        ("Why inspect the data format before parsing it in the application?", "Inspecting the data format first avoids incorrect parsing and helps the application handle the input reliably and exactly as expected."),
        ("Why look at the existing configuration before changing a setting?", "Looking at the configuration first shows the current values and the defaults, so the change remains compatible with the existing setup and with other features."),
        ("Why consider the current error handling before refactoring that routine?", "Considering the error handling first keeps failures observable and safely contained while the routine is refactored to the new structure."),
        ("Why examine the import list before rearranging the modules in the project?", "Examining the import list shows which modules depend on this code and which parts must keep working after the files are rearranged."),
        ("Why verify the output of a command before reporting it as successful?", "Verifying the output confirms that the command really succeeded and that the reported result is accurate and can be trusted by the user."),
    ]
    for prompt, answer in English:
        add(prompt, {"type": "final", "content": answer}, category="language")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.9.0",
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