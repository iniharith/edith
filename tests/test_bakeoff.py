from pathlib import Path

import pytest

from edith.bakeoff.runner import BakeoffError, _eligible
from edith.training.registry import ModelRegistry

ROOT = Path(__file__).resolve().parents[1]


def test_bakeoff_requires_two_eligible_local_students() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    eligible = _eligible(registry, ["edith", "qwen2.5-coder:3b"])
    assert [entry.name for entry in eligible] == ["edith", "qwen2.5-coder:3b"]
    with pytest.raises(BakeoffError, match="at least two"):
        _eligible(registry, ["edith"])
    with pytest.raises(BakeoffError, match="eligible"):
        _eligible(registry, ["deterministic-critic", "edith"])


def test_bakeoff_candidate_identity_is_stable() -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    assert registry.get("qwen2.5-coder:3b").checksum == "ollama:f72c60cabf62"
    assert "qwen2.5-coder:3b" in registry.document.model_dump_json()
