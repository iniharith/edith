"""Check every complete action target with the local Gemma chat template, without weights."""

import json
import sys
from pathlib import Path

from transformers import AutoProcessor

from edith.training.action_data import action_conversation, mask_final_action

directory = Path(sys.argv[1])
processor = AutoProcessor.from_pretrained("models/base/gemma-4-E2B-it", local_files_only=True)
rows = [json.loads(line) for line in (directory / "train.jsonl").read_text().splitlines()]
lengths = []
failures = []
for row in rows:
    messages = action_conversation(row)
    full = processor.apply_chat_template(messages, tokenize=False, enable_thinking=False)
    prompt = processor.apply_chat_template(
        messages[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    ids = processor.tokenizer(full, add_special_tokens=False)["input_ids"]
    prompt_ids = processor.tokenizer(prompt, add_special_tokens=False)["input_ids"]
    try:
        mask_final_action(ids, prompt_ids)
    except ValueError:
        failures.append(row["id"])
    lengths.append(len(ids))
audit = {
    "records": len(rows),
    "max_tokens": max(lengths),
    "over_1536": sum(length > 1536 for length in lengths),
    "prefix_failures": failures,
    "lengths": lengths,
}
(directory / "token-audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
print({key: value for key, value in audit.items() if key != "lengths"}, flush=True)
raise SystemExit(0 if not failures and max(lengths) <= 1536 else 2)
