import json
from pathlib import Path

import pytest

from edith.training.promotion import AdapterStore


def _report(path: Path, passed: int, total: int = 2) -> None:
    path.write_text(
        json.dumps({"fixtures_passed": passed, "fixtures_total": total}), encoding="utf-8"
    )


def test_promotion_requires_measurable_improvement(tmp_path: Path) -> None:
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    baseline = tmp_path / "baseline.json"
    candidate = tmp_path / "candidate.json"
    _report(baseline, 1)
    _report(candidate, 1)
    decision = AdapterStore(tmp_path / "store").promote(adapter, "coding-v1", baseline, candidate)
    assert not decision.promoted
    assert not (tmp_path / "store" / "current.json").exists()


def test_promotion_and_rollback_keep_previous_pointer(tmp_path: Path) -> None:
    adapter_one = tmp_path / "adapter-one"
    adapter_two = tmp_path / "adapter-two"
    adapter_one.mkdir()
    adapter_two.mkdir()
    baseline = tmp_path / "baseline.json"
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    _report(baseline, 0)
    _report(first, 2)
    _report(second, 2)
    store = AdapterStore(tmp_path / "store")
    assert store.promote(adapter_one, "coding-v1", baseline, first).promoted
    improved_baseline = tmp_path / "improved-baseline.json"
    _report(improved_baseline, 1)
    assert store.promote(adapter_two, "coding-v2", improved_baseline, second).promoted
    assert json.loads((store.root / "current.json").read_text())["adapter"] == "coding-v2"
    assert store.rollback()["adapter"] == "coding-v1"


def test_rollback_requires_previous_adapter(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="previous adapter"):
        AdapterStore(tmp_path / "store").rollback()
