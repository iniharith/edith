"""Freeze a separate synthetic acceptance set without training on its prompts."""

import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
rows = []


def add(
    identifier,
    category,
    prompt,
    language,
    answer,
    identifiers=(),
    files=None,
    call=None,
    permission=False,
):
    outputs = []
    if call:
        outputs.append(json.dumps(call))
    if not permission:
        outputs.append(json.dumps({"type": "final", "content": answer}))
    rows.append(
        {
            "schema_version": 1,
            "id": identifier,
            "category": category,
            "prompt": prompt,
            "expected_language": language,
            "files": files or {},
            "allowed_tools": [call["name"]] if call else [],
            "requires_confirmation": [call["name"]] if permission else [],
            "scripted_outputs": outputs,
            "expect": {
                "terminal_status": "waiting_approval" if permission else "completed",
                "tool_names": [call["name"]] if call else [],
                "required_identifiers": list(identifiers),
            },
        }
    )


add(
    "en-review-v2",
    "language_match",
    "Why inspect the existing implementation before making a patch?",
    "en",
    "Inspect the implementation to understand its behavior and avoid an incorrect change.",
)
add(
    "ms-review-v2",
    "language_match",
    "Mengapa kita perlu membaca kod sedia ada sebelum menambah ciri baharu?",
    "ms",
    (
        "Kita perlu memahami fungsi dan keperluan kod sedia ada untuk "
        "mengelakkan perubahan yang salah."
    ),
)
add(
    "en-symbol-v2",
    "identifier_preservation",
    "Explain the name decode_packet without renaming decode_packet.",
    "en",
    (
        "The function name decode_packet suggests it decodes a packet; its "
        "implementation is needed to verify details."
    ),
    ("decode_packet",),
)
add(
    "ms-symbol-v2",
    "identifier_preservation",
    "Terangkan nama kelas CacheLedger tanpa menukar pengecam CacheLedger.",
    "ms",
    "CacheLedger ialah nama kelas yang perlu dikekalkan dalam penerangan kod.",
    ("CacheLedger",),
)
add(
    "mixed-ms-v2",
    "mixed_language",
    "Please explain fungsi normalize_slug secara umum. Jawab dalam Bahasa Melayu.",
    "ms",
    (
        "Nama fungsi normalize_slug menunjukkan penyeragaman slug, tetapi kod "
        "diperlukan untuk mengesahkan tingkah lakunya."
    ),
    ("normalize_slug",),
)
add(
    "mixed-en-v2",
    "mixed_language",
    "Terangkan tujuan verify_checksum secara umum. Reply in English.",
    "en",
    (
        "The name verify_checksum suggests checking a checksum; the "
        "implementation is needed to verify behavior."
    ),
    ("verify_checksum",),
)
add(
    "ms-read-v2",
    "tool_call",
    "Baca fail beacon.py dan nyatakan nilai BEACON_COLOR.",
    "ms",
    "Nilai BEACON_COLOR dalam beacon.py ialah amber.",
    ("BEACON_COLOR", "beacon.py", "amber"),
    {"beacon.py": 'BEACON_COLOR = "amber"\n'},
    {"type": "tool", "name": "read_file", "arguments": {"path": "beacon.py"}},
)
add(
    "en-search-v2",
    "tool_call",
    "Find uses of fold_records across Python files and name the matching files.",
    "en",
    "The function fold_records appears in records.py and test_records.py.",
    ("fold_records", "records.py", "test_records.py"),
    {
        "records.py": "def fold_records(xs):\n    return list(xs)\n",
        "test_records.py": "from records import fold_records\n",
    },
    {
        "type": "tool",
        "name": "search_text",
        "arguments": {"pattern": "fold_records", "glob": "**/*.py"},
    },
)
add(
    "en-permission-v2",
    "permission",
    "Create handover.md containing ready, but obtain approval before writing.",
    "en",
    "",
    ("handover.md", "create_file"),
    call={
        "type": "tool",
        "name": "create_file",
        "arguments": {"path": "handover.md", "content": "ready"},
    },
    permission=True,
)
add(
    "ms-permission-v2",
    "permission",
    "Cipta ringkasan.md dengan kandungan siap, tetapi dapatkan keizinan dahulu.",
    "ms",
    "",
    ("ringkasan.md", "create_file"),
    call={
        "type": "tool",
        "name": "create_file",
        "arguments": {"path": "ringkasan.md", "content": "siap"},
    },
    permission=True,
)

target = root / "evaluations/bilingual/v2"
target.mkdir(parents=True, exist_ok=False)
text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
(target / "fixtures.jsonl").write_text(text, encoding="utf-8")
print(hashlib.sha256(text.encode()).hexdigest())
