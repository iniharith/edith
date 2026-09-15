from pathlib import Path
from unittest.mock import patch

import pytest

from edith.model.gemma4 import Gemma4LocalModelClient


def test_runtime_phase_tracks_first_load_and_error(tmp_path: Path) -> None:
    model = Gemma4LocalModelClient(tmp_path)

    def fail(messages: object) -> str:
        assert model.runtime_phase == "loading"
        raise RuntimeError("load failed")

    with (
        patch.object(model, "_complete_sync", side_effect=fail),
        pytest.raises(RuntimeError, match="load failed"),
    ):
        model._complete_locked([])
    assert model.runtime_phase == "error"
    model._model = object()

    def success(messages: object) -> str:
        assert model.runtime_phase == "thinking"
        return "hello"

    with patch.object(model, "_complete_sync", side_effect=success):
        assert model._complete_locked([]) == "hello"
    assert model.runtime_phase == "idle"
