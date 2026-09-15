from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from edith.retrieval.embedding import OnnxMultilingualEmbedder

ROOT = Path(__file__).resolve().parents[3]
REPOSITORY = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
FILES = {
    "config.json": "config.json",
    "sentence_bert_config.json": "sentence_bert_config.json",
    "special_tokens_map.json": "special_tokens_map.json",
    "tokenizer.json": "tokenizer.json",
    "tokenizer_config.json": "tokenizer_config.json",
    "onnx/model_quint8_avx2.onnx": "model.onnx",
}


def _setup(model_dir: Path) -> None:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise RuntimeError("Install EDITH with the rag dependency group") from exc
    model_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for remote_name, local_name in FILES.items():
        cached = Path(hf_hub_download(REPOSITORY, remote_name, revision=REVISION))
        destination = model_dir / local_name
        destination.write_bytes(cached.read_bytes())
        hashes[local_name] = hashlib.sha256(destination.read_bytes()).hexdigest()
    manifest = {
        "schema_version": 1,
        "model_id": f"{REPOSITORY}@{REVISION}:onnx-quint8-avx2",
        "source": REPOSITORY,
        "revision": REVISION,
        "license": "Apache-2.0",
        "runtime": "onnxruntime-cpu",
        "quantization": "QUInt8 AVX2",
        "pooling": "attention-mask mean pooling with L2 normalization",
        "dimension": 384,
        "max_length": 128,
        "files_sha256": hashes,
    }
    serialized = json.dumps(manifest, indent=2, sort_keys=True)
    (model_dir / "manifest.json").write_text(serialized, encoding="utf-8")
    tracked_manifest = ROOT / "models" / "manifests" / "multilingual-minilm-l12-v2.json"
    tracked_manifest.parent.mkdir(parents=True, exist_ok=True)
    tracked_manifest.write_text(serialized, encoding="utf-8")
    OnnxMultilingualEmbedder(model_dir, tracked_manifest)
    print(f"Local embedding model ready: {model_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH local embedding model controls")
    parser.add_argument("command", choices=("setup", "status"))
    parser.add_argument(
        "--model-path",
        default=str(ROOT / "models" / "embeddings" / "multilingual-minilm-l12-v2"),
    )
    args = parser.parse_args()
    model_dir = Path(args.model_path).resolve()
    if args.command == "setup":
        _setup(model_dir)
    else:
        embedder = OnnxMultilingualEmbedder(
            model_dir, ROOT / "models" / "manifests" / "multilingual-minilm-l12-v2.json"
        )
        print(json.dumps({"model_id": embedder.model_id, "dimension": embedder.dimension}))


if __name__ == "__main__":
    main()
