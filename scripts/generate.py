"""Generate text locally from an EDITH checkpoint."""
import argparse
import gc
from tokenizers import Tokenizer
from model.architecture import build_model
from model.profiles import PROFILES

def sample(logits, temperature: float, top_k: int):
    import torch
    logits = logits.float() / temperature
    if top_k > 0:
        values, _ = torch.topk(logits, min(top_k, logits.size(-1)))
        logits[logits < values[-1]] = float("-inf")
    # Sampling on CPU avoids a Windows/WDDM CUDA multinomial allocation failure on RTX 50-series.
    return torch.multinomial(torch.softmax(logits, dim=-1).cpu(), 1)

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--prompt", default="EDITH")
    parser.add_argument("--max-new-tokens", type=int, default=32)
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--top-k", type=int, default=40)
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    args = parser.parse_args()
    if not 1 <= args.max_new_tokens <= 512 or not 0.05 <= args.temperature <= 5.0:
        raise SystemExit("generation arguments exceed safe bounds")
    import torch
    device = ("cuda" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    spec = PROFILES[checkpoint["profile"]]
    model = build_model(spec).to(device=device, dtype=torch.bfloat16 if device == "cuda" else torch.float32)
    model.load_state_dict(checkpoint["model"]); del checkpoint; gc.collect()
    if device == "cuda": torch.cuda.empty_cache()
    model.eval()
    tokenizer = Tokenizer.from_file(args.tokenizer)
    ids = tokenizer.encode(args.prompt).ids
    bos_id = tokenizer.token_to_id("<bos>") or 1
    with torch.no_grad():
        for _ in range(args.max_new_tokens):
            context = ids[-spec.max_sequence_length:]
            model_context = [bos_id] * max(0, 8 - len(context)) + context
            tokens = torch.tensor(model_context, dtype=torch.long, device=device).unsqueeze(0)
            next_id = int(sample(model(tokens)[0, -1], args.temperature, args.top_k))
            ids.append(next_id)
    print(tokenizer.decode(ids))

if __name__ == "__main__": main()
