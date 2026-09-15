import sys
from pathlib import Path

import pytest

from edith import cli
from edith.config import Settings


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        model="test",
        model_base_url="http://127.0.0.1:1/v1",
        model_api_key="local",
        host="127.0.0.1",
        port=8765,
        allowed_workspaces=(tmp_path,),
        data_dir=tmp_path / "data",
        max_agent_steps=2,
        command_timeout_seconds=5,
        semantic_retrieval_enabled=False,
        personal_memory_enabled=False,
    )


def test_valid_cli_invocation_runs_chat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    async def fake_chat(settings, workspace, prompt, images, retain_memory, learn, web, computer):
        calls.append((settings, workspace, prompt, images, retain_memory, learn, web, computer))
        return 0

    monkeypatch.setattr(cli.Settings, "from_env", lambda: _settings(tmp_path))
    monkeypatch.setattr(cli, "_chat", fake_chat)
    monkeypatch.setattr(sys, "argv", ["edith", "--workspace", str(tmp_path), "Semak ujian"])
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 0
    assert calls[0][1:] == (tmp_path, "Semak ujian", [], True, True, False, False)


def test_cli_requires_prompt_when_image_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli.Settings, "from_env", lambda: _settings(tmp_path))
    monkeypatch.setattr(
        sys, "argv", ["edith", "--workspace", str(tmp_path), "--image", "screen.png"]
    )
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 2
