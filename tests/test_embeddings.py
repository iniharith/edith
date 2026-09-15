from pathlib import Path

import pytest

from edith.retrieval.embedding import (
    EmbeddingError,
    HashingEmbedder,
    OnnxMultilingualEmbedder,
    cosine,
    pack_vector,
    unpack_vector,
)


def test_hashing_embeddings_are_stable_normalized_and_rankable() -> None:
    embedder = HashingEmbedder(64)
    first, repeated, unrelated = embedder.embed(
        ["pytest failure repair", "pytest failure repair", "bahasa melayu preference"]
    )
    assert first == repeated
    assert cosine(first, repeated) == pytest.approx(1.0)
    assert cosine(first, unrelated) < 1.0
    assert unpack_vector(pack_vector(first), 64) == pytest.approx(first)


def test_onnx_embedder_requires_a_verified_local_manifest(tmp_path: Path) -> None:
    with pytest.raises(EmbeddingError, match="manifest is missing"):
        OnnxMultilingualEmbedder(tmp_path)
