from pathlib import Path

import pytest

from edith.training.train_lora import reserve_training_output


def test_training_never_overwrites_existing_artifacts(tmp_path: Path) -> None:
    output = tmp_path / "candidate"
    reserve_training_output(output)
    artifact = output / "adapter_model.safetensors"
    artifact.write_bytes(b"existing weights")
    with pytest.raises(ValueError, match="already exists"):
        reserve_training_output(output)
    assert artifact.read_bytes() == b"existing weights"


def test_interrupted_empty_output_is_preserved(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="new adapter directory"):
        reserve_training_output(tmp_path)
