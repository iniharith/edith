from pathlib import Path

from test_server import settings

from edith.runtime import build_agent


def test_real_agent_factory_constructs_tools_without_loading_model(tmp_path: Path) -> None:
    agent = build_agent(settings(tmp_path), tmp_path)
    assert agent.tools.workspace == tmp_path
    assert "read_file" in {schema["name"] for schema in agent.schemas()}
