"""Local placement diagnostic; no optimizer step or adapter promotion."""

from pathlib import Path

import torch

from edith.model.gemma4 import Gemma4LocalModelClient

torch.set_num_threads(2)
client = Gemma4LocalModelClient(Path("models/base/gemma-4-E2B-it"))
model, processor = client._load()
print("loaded", model.device, flush=True)
for name, module in model.named_modules():
    if name.endswith("embed_tokens_per_layer"):
        print("lookup", name, module.weight.device, flush=True)
inputs = processor.apply_chat_template(
    [{"role": "user", "content": "Reply briefly: hello."}],
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
    add_generation_prompt=True,
    enable_thinking=False,
).to("cuda:0")
with torch.no_grad():
    output = model.generate(**inputs, max_new_tokens=32, do_sample=False)
print(
    processor.decode(output[0][inputs["input_ids"].shape[-1] :], skip_special_tokens=True),
    flush=True,
)
