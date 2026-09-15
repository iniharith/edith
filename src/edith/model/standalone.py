from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from edith.model.client import LocalModelClient, ModelError
from edith.zero.config import ZeroConfig
from edith.zero.model import create_model
from edith.zero.tokenizer import ByteTokenizer


class StandaloneModelClient(LocalModelClient):
    """Local checkpoint client boundary; it never contacts a model server."""

    def __init__(self, model_path: Path) -> None:
        super().__init__("", "edith", api_key="", json_mode=True)
        self.model_path = model_path.resolve()
        self._model: Any = None
        self._tokenizer = ByteTokenizer()

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        if not self.model_path.is_file():
            raise ModelError(f"Standalone EDITH checkpoint is missing: {self.model_path}")
        try:
            import torch

            checkpoint = torch.load(self.model_path, map_location="cpu", weights_only=True)
            config = ZeroConfig(**checkpoint["config"])
            model = create_model(config)
            model.load_state_dict(checkpoint["state_dict"])
            model.eval()
            self._model = model
            return model
        except (ImportError, KeyError, TypeError, RuntimeError, OSError) as exc:
            raise ModelError(f"Standalone EDITH checkpoint could not be loaded: {exc}") from exc

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        try:
            import torch
        except ImportError as exc:
            raise ModelError("Standalone EDITH inference requires PyTorch") from exc
        model = self._load()
        prompt = json.dumps(list(messages), ensure_ascii=False, sort_keys=True)
        tokens = self._tokenizer.encode(prompt)[:1_023]
        generated: list[int] = []
        for _ in range(512):
            input_ids = torch.tensor([tokens[-1_023:]], dtype=torch.long)
            with torch.no_grad():
                logits = model(input_ids)
            next_token = int(logits[:, -1, :].argmax(dim=-1).item())
            if next_token == self._tokenizer.eos_id:
                break
            tokens.append(next_token)
            generated.append(next_token)
        return self._tokenizer.decode(generated)

    async def health(self) -> bool:
        return self.model_path.is_file()
