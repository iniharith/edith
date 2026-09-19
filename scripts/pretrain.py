"""Bounded, checkpointed EDITH pretraining runner."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from tokenizers import Tokenizer
from model.architecture import build_model
from model.profiles import PROFILES

def hash_files(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus")
    parser.add_argument("--shards")
    parser.add_argument("--tokenizer")
    parser.add_argument("--output", default="outputs/checkpoint-200m.pt")
    parser.add_argument("--profile", choices=PROFILES, default="edith-200m")
    parser.add_argument("--sequence-length", type=int, default=128)
    parser.add_argument("--steps", type=int, default=10)
    parser.add_argument("--gradient-accumulation", type=int, default=1)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--validation-tokens", type=int, default=256)
    args = parser.parse_args()
    if not 1 <= args.steps <= 10000 or not 16 <= args.sequence_length <= 2048 or not 1 <= args.gradient_accumulation <= 1024:
        raise SystemExit("training arguments exceed safe runner bounds")
    import torch
    if not torch.cuda.is_available(): raise SystemExit("CUDA is required for this profile")
    if bool(args.corpus) == bool(args.shards): raise SystemExit("provide exactly one of --corpus or --shards")
    validation_ids = None
    if args.shards:
        shard_manifest = json.loads(Path(args.shards).read_text(encoding="utf-8"))
        tokenizer_path = args.tokenizer or shard_manifest["tokenizer_file"]
        train_path, validation_path = Path(shard_manifest["train_file"]), Path(shard_manifest["validation_file"])
        ids = np.memmap(train_path, dtype=np.uint32, mode="r")
        validation_ids = np.memmap(validation_path, dtype=np.uint32, mode="r")
        corpus_hash = hash_files(train_path, validation_path)
    else:
        if not args.tokenizer: raise SystemExit("--tokenizer is required with --corpus")
        tokenizer_path = args.tokenizer; corpus_bytes = Path(args.corpus).read_bytes()
        corpus_hash = hashlib.sha256(corpus_bytes).hexdigest()
        tokenizer = Tokenizer.from_file(tokenizer_path); ids = tokenizer.encode(corpus_bytes.decode("utf-8")).ids
    tokenizer_bytes = Path(tokenizer_path).read_bytes(); tokenizer_hash = hashlib.sha256(tokenizer_bytes).hexdigest()
    required = args.sequence_length + 1
    if len(ids) < required: ids = (ids * (required // max(1, len(ids)) + 1))[:required]
    spec = PROFILES[args.profile]; torch.manual_seed(42)
    model = build_model(spec).to("cuda", dtype=torch.bfloat16)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4, foreach=False)
    target = Path(args.output); completed_steps = 0
    if args.resume:
        if not target.is_file(): raise SystemExit("resume checkpoint does not exist")
        checkpoint = torch.load(target, map_location="cpu", weights_only=False)
        if checkpoint["profile"] != args.profile or checkpoint["corpus_hash"] != corpus_hash or checkpoint["tokenizer_hash"] != tokenizer_hash:
            raise SystemExit("checkpoint profile, corpus, or tokenizer does not match")
        model.load_state_dict(checkpoint["model"]); optimizer.load_state_dict(checkpoint["optimizer"])
        completed_steps = int(checkpoint["completed_steps"]); torch.set_rng_state(checkpoint["rng_state"])
    model.train(); losses = []
    for step in range(args.steps):
        optimizer.zero_grad(set_to_none=True); total = 0.0
        for micro in range(args.gradient_accumulation):
            start = (((completed_steps + step) * args.gradient_accumulation + micro) * args.sequence_length) % max(1, len(ids) - required)
            batch = torch.as_tensor(np.asarray(ids[start:start + required], dtype=np.int64), device="cuda", dtype=torch.long).unsqueeze(0)
            logits = model(batch[:, :-1])
            loss = torch.nn.functional.cross_entropy(logits.reshape(-1, spec.vocab_size), batch[:, 1:].reshape(-1))
            (loss / args.gradient_accumulation).backward(); total += float(loss.detach())
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, foreach=False); optimizer.step(); losses.append(total / args.gradient_accumulation)
    model.eval(); validation_source = validation_ids if validation_ids is not None and len(validation_ids) > 16 else ids
    validation_length = min(args.validation_tokens, max(16, len(validation_source) - 1), spec.max_sequence_length)
    validation = torch.tensor(np.asarray(validation_source[-validation_length - 1:], dtype=np.int64), device="cuda").unsqueeze(0)
    with torch.no_grad():
        validation_logits = model(validation[:, :-1])
        validation_loss = float(torch.nn.functional.cross_entropy(validation_logits.reshape(-1, spec.vocab_size), validation[:, 1:].reshape(-1)))
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"profile": args.profile, "model": {key: value.cpu() for key, value in model.state_dict().items()},
                "optimizer": optimizer.state_dict(), "completed_steps": completed_steps + args.steps,
                "corpus_hash": corpus_hash, "tokenizer_hash": tokenizer_hash, "rng_state": torch.get_rng_state(),
                "weights_origin": "random_initialization"}, target)
    metadata = {"checkpoint": str(target), "profile": args.profile, "parameters": sum(p.numel() for p in model.parameters()),
                "completed_steps": completed_steps + args.steps, "steps_this_run": args.steps,
                "sequence_length": args.sequence_length, "losses": losses, "validation_loss": validation_loss,
                "validation_perplexity": math.exp(min(20.0, validation_loss)), "corpus_hash": corpus_hash,
                "tokenizer_hash": tokenizer_hash,
                "weights_origin": "random_initialization"}
    target.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))

if __name__ == "__main__": main()
