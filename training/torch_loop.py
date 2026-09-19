"""Minimal causal-language-model training step for the EDITH architecture."""
def train_step(model, optimizer, token_ids):
    try:
        import torch.nn.functional as F
    except ImportError as exc:
        raise RuntimeError("PyTorch training dependency is not installed") from exc
    model.train(); optimizer.zero_grad(set_to_none=True)
    logits = model(token_ids[:, :-1])
    loss = F.cross_entropy(logits.reshape(-1, logits.size(-1)), token_ids[:, 1:].reshape(-1))
    loss.backward(); optimizer.step()
    return float(loss.detach())
