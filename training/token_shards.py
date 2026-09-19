"""Binary token shards and deterministic memory-mapped sampling."""
from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
from tokenizers import Tokenizer

@dataclass(frozen=True)
class ShardManifest:
    train_file: str
    validation_file: str
    dtype: str
    train_tokens: int
    validation_tokens: int
    tokenizer_file: str

def build_shards(corpus: str | Path, tokenizer_file: str | Path, output_dir: str | Path,
                 validation_fraction: float = 0.01) -> Path:
    if not 0.001 <= validation_fraction <= 0.2:
        raise ValueError("validation fraction must be between 0.001 and 0.2")
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    ids = np.asarray(tokenizer.encode(Path(corpus).read_text(encoding="utf-8")).ids, dtype=np.uint32)
    if ids.size < 100:
        raise ValueError("corpus must contain at least 100 tokens")
    validation_count = max(1, int(ids.size * validation_fraction))
    output = Path(output_dir); output.mkdir(parents=True, exist_ok=True)
    train_path, validation_path = output / "train.bin", output / "validation.bin"
    ids[:-validation_count].tofile(train_path); ids[-validation_count:].tofile(validation_path)
    manifest = ShardManifest(str(train_path), str(validation_path), "uint32",
                             int(ids.size - validation_count), validation_count, str(tokenizer_file))
    manifest_path = output / "shards.json"
    manifest_path.write_text(json.dumps(manifest.__dict__, indent=2), encoding="utf-8")
    return manifest_path

class TokenShard:
    def __init__(self, path: str | Path) -> None:
        self.tokens = np.memmap(path, dtype=np.uint32, mode="r")

    def batch(self, offset: int, sequence_length: int) -> np.ndarray:
        required = sequence_length + 1
        if required > len(self.tokens):
            raise ValueError("shard is shorter than the requested sequence")
        start = offset % (len(self.tokens) - sequence_length)
        return np.asarray(self.tokens[start:start + required], dtype=np.int64)
