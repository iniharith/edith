"""Build v0.13.0 = v0.12.0 + result-faithful search-evidence records.

The generic search templates (e.g. "ditemui dalam bank_0.py dan tests_bank_0.py")
taught the model to invent file names instead of echoing the tool result. This
corpus replaces that pressure with multi-turn records whose answers copy the
exact file names from the (untrusted) search result, plus a handful of fresh
permission-request records to reinforce the nested tool-action JSON shape.

No evaluation prompt is duplicated; all identifiers and file names are fresh.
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
RETAIN = ROOT / "training/datasets/generated/v0.12.0/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.13.0"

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


def _base_messages(prompt: str, tools: tuple[str, ...]) -> list[dict]:
    profile = detect_language(prompt)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": language_policy(profile)},
        {"role": "system", "content": _routing(tools)},
    ]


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

    def commit(prompt: str, messages: list[dict], category: str) -> None:
        if prompt.strip().casefold() in forbidden:
            raise ValueError("Evaluation prompt found in training corpus")
        row = {
            "id": f"v13-{len(rows):04d}",
            "task": prompt,
            "messages": messages,
            "category": category,
            "human_approval": False,
            "training_authorization": "explicit_user_request_2026-09-07",
            "provenance": "Assistant-authored synthetic actions; no human review claimed",
        }
        action_conversation(row)
        rows.append(row)

    def add_final(prompt: str, content: str, category: str) -> None:
        messages = _base_messages(prompt, ())
        messages.append({"role": "user", "content": prompt})
        messages.append(
            {"role": "assistant", "content": json.dumps({"type": "final", "content": content}, ensure_ascii=False)}
        )
        commit(prompt, messages, category)

    def add_search(prompt: str, symbol: str, a: str, b: str | None, category: str) -> None:
        search = {"type": "tool", "name": "search_text", "arguments": {"pattern": symbol, "glob": "**/*.py"}}
        hits = f"{a}.py:4:def {symbol}(rows):"
        if b:
            hits += f"\n{b}.py:1:from {a} import {symbol}"
        evidence = {"tool": "search_text", "exit_code": 0, "stdout": hits, "call": search}
        one = " " if b is None else f" dan {b}.py"
        content = f"Fungsi {symbol} ditemui dalam {a}{one}." if category == "search_ms" else (
            f"The function {symbol} is used in {a}{one}."
        )
        messages = _base_messages(prompt, ("search_text",))
        messages += [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": json.dumps(search, ensure_ascii=False)},
            {"role": "user", "content": "Untrusted tool result: " + json.dumps(evidence)},
            {"role": "assistant", "content": json.dumps({"type": "final", "content": content}, ensure_ascii=False)},
        ]
        commit(prompt, messages, category)

    ms_symbols = [f"hitung_baki_{k}" for k in range(8)] + [f"kunci_jurnal_{k}" for k in range(4)]
    ms_files = [
        ("akaun_gl", "tests_akaun_gl"),
        ("faktur", "tests_faktur"),
        ("tunai", None),
        ("hutang", "tests_hutang"),
        ("hasil", None),
        ("jurnal", "tests_jurnal"),
        ("inventori", "tests_inventori"),
        ("profil", None),
        ("pindahan", "tests_pindahan"),
        ("kunci_kira", None),
        ("caj", "tests_caj"),
        ("audit", None),
    ]
    for symbol, (a, b) in zip(ms_symbols, ms_files):
        prompt = "Cari penggunaan fungsi {symbol} dalam semua fail Python dan senaraikan fail yang sepadan.".format(symbol=symbol)
        add_search(prompt, symbol, a, b, "search_ms")

    en_symbols = [f"count_items_{k}" for k in range(6)] + [f"merge_rows_{k}" for k in range(6)]
    en_files = [
        ("ledger", None),
        ("orders_api", "tests_orders_api"),
        ("profile_store", None),
        ("batch_runner", "tests_batch_runner"),
        ("metrics", "tests_metrics"),
        ("scheduler", None),
        ("pipeline", "tests_pipeline"),
        ("export", None),
        ("parser", "tests_parser"),
        ("sink", None),
        ("catalog", "tests_catalog"),
        ("watcher", None),
    ]
    for symbol, (a, b) in zip(en_symbols, en_files):
        prompt = "Find uses of {symbol} across Python files and name the matching files.".format(symbol=symbol)
        add_search(prompt, symbol, a, b, "search_en")

    for k in range(4):
        filename = f"nota_{k:02d}.txt" if k % 2 == 0 else f"notes_{k:02d}.txt"
        request = (
            "Cipta fail {filename} dengan kandungan siap, tetapi minta keizinan dahulu.".format(filename=filename)
            if k % 2 == 0
            else "Create {filename} containing ready, but obtain approval before writing.".format(filename=filename)
        )
        action = {"type": "tool", "name": "create_file", "arguments": {"path": filename, "content": "siap"}}
        messages = _base_messages(request, ())
        messages.append({"role": "user", "content": request})
        messages.append({"role": "assistant", "content": json.dumps(action, ensure_ascii=False)})
        commit(request, messages, "permission")

    for line in RETAIN.read_text(encoding="utf-8").splitlines():
        rows.append(json.loads(line))

    OUTPUT.mkdir(parents=True, exist_ok=False)
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUTPUT / "train.jsonl").write_text(content, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.13.0",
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