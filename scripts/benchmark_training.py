"""Bounded CUDA training benchmark for an EDITH profile."""
import argparse
import json
import time
from model.architecture import build_model
from model.profiles import PROFILES
from training.torch_loop import train_step

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES, default="edith-200m")
    parser.add_argument("--sequence-length", type=int, default=64)
    parser.add_argument("--steps", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.steps <= 10 or not 8 <= args.sequence_length <= 512:
        raise SystemExit("benchmark bounds: 1-10 steps and sequence length 8-512")
    import torch
    if not torch.cuda.is_available():
        raise SystemExit("CUDA is not available")
    spec = PROFILES[args.profile]; torch.manual_seed(42); torch.cuda.reset_peak_memory_stats()
    model = build_model(spec).to(device="cuda", dtype=torch.bfloat16)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4)
    tokens = torch.randint(0, spec.vocab_size, (1, args.sequence_length + 1), device="cuda")
    started = time.perf_counter(); losses = []
    for _ in range(args.steps): losses.append(train_step(model, optimizer, tokens))
    torch.cuda.synchronize(); elapsed = time.perf_counter() - started
    print(json.dumps({"profile": args.profile, "parameters": sum(p.numel() for p in model.parameters()),
                      "steps": args.steps, "sequence_length": args.sequence_length,
                      "tokens_per_second": args.steps * args.sequence_length / elapsed,
                      "peak_vram_gib": torch.cuda.max_memory_allocated() / 1024 ** 3,
                      "loss": losses[-1]}, indent=2))

if __name__ == "__main__": main()
