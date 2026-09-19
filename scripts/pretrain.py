"""Bounded, checkpointed EDITH pretraining runner."""
import argparse
import json
from pathlib import Path
from tokenizers import Tokenizer
from model.architecture import build_model
from model.profiles import PROFILES

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--output", default="outputs/checkpoint-200m.pt")
    parser.add_argument("--profile", choices=PROFILES, default="edith-200m")
    parser.add_argument("--sequence-length", type=int, default=128)
    parser.add_argument("--steps", type=int, default=10)
    parser.add_argument("--gradient-accumulation", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.steps <= 10000 or not 16 <= args.sequence_length <= 2048 or not 1 <= args.gradient_accumulation <= 1024:
        raise SystemExit("training arguments exceed safe runner bounds")
    import torch
    if not torch.cuda.is_available(): raise SystemExit("CUDA is required for this profile")
    tokenizer = Tokenizer.from_file(args.tokenizer)
    ids = tokenizer.encode(Path(args.corpus).read_text(encoding="utf-8")).ids
    required = args.sequence_length + 1
    if len(ids) < required: ids = (ids * (required // max(1, len(ids)) + 1))[:required]
    spec = PROFILES[args.profile]; torch.manual_seed(42)
    model = build_model(spec).to("cuda", dtype=torch.bfloat16)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4)
    model.train(); losses = []
    for step in range(args.steps):
        optimizer.zero_grad(set_to_none=True); total = 0.0
        for micro in range(args.gradient_accumulation):
            start = ((step * args.gradient_accumulation + micro) * args.sequence_length) % max(1, len(ids) - required)
            batch = torch.tensor(ids[start:start + required], device="cuda").unsqueeze(0)
            logits = model(batch[:, :-1])
            loss = torch.nn.functional.cross_entropy(logits.reshape(-1, spec.vocab_size), batch[:, 1:].reshape(-1))
            (loss / args.gradient_accumulation).backward(); total += float(loss.detach())
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); optimizer.step(); losses.append(total / args.gradient_accumulation)
    target = Path(args.output); target.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"profile": args.profile, "model": {key: value.cpu() for key, value in model.state_dict().items()},
                "steps": args.steps, "loss": losses[-1]}, target)
    metadata = {"checkpoint": str(target), "profile": args.profile, "parameters": sum(p.numel() for p in model.parameters()),
                "steps": args.steps, "sequence_length": args.sequence_length, "losses": losses,
                "weights_origin": "random_initialization"}
    target.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))

if __name__ == "__main__": main()
