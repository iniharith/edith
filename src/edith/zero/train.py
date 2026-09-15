from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from edith.zero.config import ZeroConfig
from edith.zero.model import create_model
from edith.zero.tokenizer import ByteTokenizer


def train(
    corpus_dir: Path,
    output: Path,
    *,
    epochs: int = 10,
    learning_rate: float = 3e-4,
) -> dict[str, Any]:
    """Train EDITH Zero from scratch on approved observable corpus data."""
    if epochs < 1 or epochs > 10_000:
        raise ValueError("epochs must be between 1 and 10000")
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError("EDITH Zero training requires PyTorch") from exc

    corpus_path = corpus_dir / "corpus.jsonl"
    manifest_path = corpus_dir / "manifest.json"
    if not corpus_path.exists() or not manifest_path.exists():
        raise ValueError("EDITH Zero corpus and manifest are required")
    texts = corpus_path.read_text(encoding="utf-8").splitlines()
    tokenizer = ByteTokenizer()
    encoded: list[list[int]] = []
    context = ZeroConfig().context_length
    for text in texts:
        if text.strip():
            tokens = tokenizer.encode(text)
            encoded.extend(
                tokens[start : start + context]
                for start in range(0, len(tokens), context)
                if len(tokens[start : start + context]) > 1
            )
    if not encoded:
        raise ValueError("EDITH Zero corpus is empty")
    config = ZeroConfig(vocab_size=tokenizer.vocab_size)
    model = create_model(config)
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    loss_fn = torch.nn.CrossEntropyLoss(ignore_index=tokenizer.pad_id)
    losses: list[float] = []
    for _ in range(epochs):
        for sequence in encoded:
            input_ids = torch.tensor([sequence[:-1]], dtype=torch.long)
            targets = torch.tensor([sequence[1:]], dtype=torch.long)
            logits = model(input_ids)
            loss = loss_fn(logits.reshape(-1, config.vocab_size), targets.reshape(-1))
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(float(loss.detach().cpu()))
    output.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "config": config.__dict__
            if hasattr(config, "__dict__")
            else {
                "vocab_size": config.vocab_size,
                "context_length": config.context_length,
                "hidden_size": config.hidden_size,
                "layers": config.layers,
                "attention_heads": config.attention_heads,
                "intermediate_size": config.intermediate_size,
                "dropout": config.dropout,
            },
            "state_dict": model.state_dict(),
            "tokenizer": "byte-v1",
            "corpus_manifest": json.loads(manifest_path.read_text(encoding="utf-8")),
            "training": {"epochs": epochs, "learning_rate": learning_rate},
        },
        output,
    )
    return {
        "trained": True,
        "model": "edith",
        "checkpoint": str(output),
        "records": len(encoded),
        "epochs": epochs,
        "final_loss": losses[-1],
        "tokenizer": "byte-v1",
    }
