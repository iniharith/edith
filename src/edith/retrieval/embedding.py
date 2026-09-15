from __future__ import annotations

import hashlib
import importlib
import json
import math
import re
from array import array
from pathlib import Path
from typing import Any, Protocol


class EmbeddingError(RuntimeError):
    pass


class Embedder(Protocol):
    model_id: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def pack_vector(vector: list[float]) -> bytes:
    values = array("f", vector)
    if values.itemsize != 4:
        raise EmbeddingError("Platform float32 representation is unsupported")
    return values.tobytes()


def unpack_vector(value: bytes, dimension: int) -> list[float]:
    values = array("f")
    values.frombytes(value)
    if len(values) != dimension:
        raise EmbeddingError("Stored embedding dimension does not match the active model")
    return values.tolist()


def cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise EmbeddingError("Cannot compare embeddings with different dimensions")
    return sum(a * b for a, b in zip(left, right, strict=True))


class HashingEmbedder:
    """Stable lexical baseline used by tests; not the production semantic model."""

    def __init__(self, dimension: int = 128) -> None:
        self.dimension = dimension
        self.model_id = f"blake2b-hashing-v1-{dimension}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        output = []
        for text in texts:
            vector = [0.0] * self.dimension
            tokens = re.findall(r"[\w$.-]+", text.casefold())
            for token in tokens:
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
                index = int.from_bytes(digest[:8], "little") % self.dimension
                vector[index] += 1.0 if digest[8] & 1 else -1.0
            norm = math.sqrt(sum(value * value for value in vector))
            output.append([value / norm for value in vector] if norm else vector)
        return output


class OnnxMultilingualEmbedder:
    def __init__(self, model_dir: Path, manifest_path: Path | None = None) -> None:
        self.model_dir = model_dir.resolve()
        manifest_path = manifest_path or self.model_dir / "manifest.json"
        if not manifest_path.is_file():
            raise EmbeddingError(f"Embedding manifest is missing: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.model_id = str(manifest["model_id"])
        self.dimension = int(manifest["dimension"])
        self.max_length = int(manifest["max_length"])
        self._verify_files(dict(manifest["files_sha256"]))
        try:
            tokenizers = importlib.import_module("tokenizers")
            onnxruntime = importlib.import_module("onnxruntime")
        except ImportError as exc:
            raise EmbeddingError("Install EDITH with the rag dependency group") from exc
        self._numpy = importlib.import_module("numpy")
        self._tokenizer = tokenizers.Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=self.max_length)
        self._tokenizer.enable_padding()
        self._session = onnxruntime.InferenceSession(
            str(self.model_dir / "model.onnx"), providers=["CPUExecutionProvider"]
        )
        self._input_names = {item.name for item in self._session.get_inputs()}

    def _verify_files(self, expected: dict[str, str]) -> None:
        required = {"model.onnx", "tokenizer.json"}
        if not required.issubset(expected):
            raise EmbeddingError("Embedding manifest does not contain required artifacts")
        for name, digest in expected.items():
            path = (self.model_dir / name).resolve()
            if not path.is_relative_to(self.model_dir):
                raise EmbeddingError("Embedding manifest contains an unsafe artifact path")
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise EmbeddingError(f"Embedding artifact failed verification: {name}")

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        encodings = self._tokenizer.encode_batch(texts)
        numpy = self._numpy
        ids = numpy.asarray([encoding.ids for encoding in encodings], dtype=numpy.int64)
        mask = numpy.asarray([encoding.attention_mask for encoding in encodings], dtype=numpy.int64)
        inputs: dict[str, Any] = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._input_names:
            inputs["token_type_ids"] = numpy.zeros_like(ids)
        hidden = self._session.run(None, inputs)[0]
        expanded_mask = mask[:, :, None].astype(numpy.float32)
        pooled = (hidden * expanded_mask).sum(axis=1) / expanded_mask.sum(axis=1).clip(min=1e-9)
        norms = numpy.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-9)
        normalized = pooled / norms
        if normalized.shape[1] != self.dimension:
            raise EmbeddingError("Embedding output dimension does not match its manifest")
        return [[float(value) for value in row] for row in normalized]
