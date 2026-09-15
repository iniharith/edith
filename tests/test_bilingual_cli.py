import hashlib
import json
import os
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from edith.evaluation.cli import _run
from edith.model import Gemma4LocalModelClient


@pytest.mark.asyncio
@pytest.mark.parametrize("adapter", [None, Path("candidate")])
async def test_explicit_local_evaluation_records_selection(
    tmp_path: Path, adapter: Path | None
) -> None:
    output = tmp_path / "report.json"
    # Exercise real scoring/report writing with mocked inference; no model quality claim.
    completion = AsyncMock(return_value='{"type":"final","content":"This is a test."}')
    with (
        patch.object(Gemma4LocalModelClient, "complete", completion),
        patch("edith.evaluation.cli.Settings.from_env") as settings,
    ):
        status = await _run("live", output, tmp_path / "base", adapter, adapter is None)
    settings.assert_not_called()
    report = json.loads(output.read_text(encoding="utf-8"))
    assert status == 2
    assert report["model"] == "edith"
    assert report["model_configuration"]["base_path"] == str((tmp_path / "base").resolve())
    assert report["model_configuration"]["adapter_path"] == (
        str(adapter.resolve()) if adapter else None
    )
    assert report["fixtures_total"] == 10
    source = Path(__file__).resolve().parents[1] / "src" / "edith" / "agent" / "loop.py"
    assert report["reproducibility"]["source_sha256"]["src/edith/agent/loop.py"] == (
        hashlib.sha256(source.read_bytes()).hexdigest()
    )
    try:
        torch_version = version("torch")
    except PackageNotFoundError:
        torch_version = None
    assert report["reproducibility"]["package_versions"]["torch"] == torch_version
    assert report["model_configuration"]["loading_backend"] == (
        "safetensors_pread" if os.name == "nt" else "transformers_default"
    )


@pytest.mark.asyncio
async def test_ambiguous_selection_fails_before_writing(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    with pytest.raises(ValueError, match="requires --track live"):
        await _run("live", output, tmp_path / "base")
    with pytest.raises(ValueError, match="requires --gemma-base"):
        await _run("live", output, no_adapter=True)
    with pytest.raises(ValueError, match="requires --track live"):
        await _run("reference", output, tmp_path / "base", no_adapter=True)
    with pytest.raises(ValueError, match="either"):
        await _run("live", output, tmp_path / "base", tmp_path / "adapter", True)
    assert not output.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("device_mode,dtype", [("cpu", "float32"), ("hybrid", "float16")])
async def test_report_records_selected_compute_dtype_without_loading_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, device_mode: str, dtype: str
) -> None:
    monkeypatch.setenv("EDITH_GEMMA_DEVICE", device_mode)
    output = tmp_path / "report.json"
    completion = AsyncMock(return_value='{"type":"final","content":"This is a test."}')
    with (
        patch.object(Gemma4LocalModelClient, "complete", completion),
        patch.object(Gemma4LocalModelClient, "_load", side_effect=AssertionError("No GPU load")),
    ):
        await _run("live", output, tmp_path / "base", no_adapter=True)
    report = json.loads(output.read_text(encoding="utf-8"))
    configuration = report["model_configuration"]
    assert configuration["device_map"] == device_mode
    assert configuration["quantization_compute_dtype"] == dtype
    assert configuration["requested_device_map"] == (
        {"": "cpu"}
        if device_mode == "cpu"
        else {"": 0, "model.language_model.embed_tokens_per_layer": "cpu"}
    )
