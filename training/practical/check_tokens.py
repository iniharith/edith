"""Validate real chat-template boundaries without loading model weights."""

import json
from pathlib import Path

from transformers import AutoProcessor

from edith.training.action_data import action_conversation, mask_final_action

root = Path(__file__).resolve().parents[2]
processor = AutoProcessor.from_pretrained(
    str(root / "models/base/gemma-4-E2B-it"), local_files_only=True
)
lengths = []
for line in (
    (root / "training/datasets/generated/v0.7.0/train.jsonl")
    .read_text(encoding="utf-8")
    .splitlines()
):
    messages = action_conversation(json.loads(line))
    text = processor.apply_chat_template(messages, tokenize=False, enable_thinking=False)
    prompt = processor.apply_chat_template(
        messages[:-1], tokenize=False, enable_thinking=False, add_generation_prompt=True
    )
    tokens = processor.tokenizer(text, add_special_tokens=False)["input_ids"]
    prefix = processor.tokenizer(prompt, add_special_tokens=False)["input_ids"]
    labels = mask_final_action(tokens, prefix)
    lengths.append(len(tokens))
print(json.dumps({"records": len(lengths), "max_tokens": max(lengths), "min_tokens": min(lengths)}))
