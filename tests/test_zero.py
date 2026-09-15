import importlib.util
import json
from pathlib import Path

import pytest

from edith.zero.config import ZeroConfig
from edith.zero.corpus import build_corpus
from edith.zero.model import create_model

ROOT = Path(__file__).resolve().parents[1]


def test_zero_config_is_standalone_and_laptop_sized() -> None:
    config = ZeroConfig()
    assert config.context_length == 1024
    assert config.layers == 6
    assert config.hidden_size == 384


def test_zero_corpus_accepts_only_approved_observable_records(tmp_path: Path) -> None:
    manifest = build_corpus(
        ROOT / "training" / "datasets" / "generated" / "v0.2.0",
        tmp_path / "corpus",
        "zero-test-v1",
    )
    assert manifest["records"] == 2
    assert manifest["standalone_model"] == "edith"
    lines = (tmp_path / "corpus" / "corpus.jsonl").read_text(encoding="utf-8").splitlines()
    line = lines[0]
    assert "concise_reasoning_summary" not in line
    assert json.loads(line)["final_label"] == "accepted"


def test_zero_model_requires_optional_pytorch_stack() -> None:
    if importlib.util.find_spec("torch") is not None:
        pytest.skip("PyTorch is installed in this environment")
    with pytest.raises(RuntimeError, match="optional PyTorch"):
        create_model(ZeroConfig())
