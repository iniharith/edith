"""Safe built-in tools for the deterministic prototype."""
from pathlib import Path
from .filesystem import WorkspaceFiles
from .registry import ToolRegistry, ToolSpec
from .permissions import PermissionLevel
from .sandbox import SandboxPolicy, SandboxRunner

def register_builtins(registry: ToolRegistry, workspace: str | Path) -> None:
    files = WorkspaceFiles(workspace)
    sandbox = SandboxRunner(SandboxPolicy(Path(workspace)))
    registry.register(ToolSpec("list_files", "list workspace files", {"properties": {"relative": {"type": "string"}}}), files.list_files)
    registry.register(ToolSpec("read_file", "read a workspace file", {"required": ["relative"], "properties": {"relative": {"type": "string"}}}), files.read)
    registry.register(ToolSpec("write_file", "write a workspace file", {"required": ["relative", "content"], "properties": {"relative": {"type": "string"}, "content": {"type": "string"}}}, PermissionLevel.CONFIRM, True), lambda relative, content: files.write(relative, content, approved=True))
    registry.register(ToolSpec("run_python", "run allowlisted Python in sandbox", {"required": ["script"], "properties": {"script": {"type": "string"}}}, PermissionLevel.SANDBOX), lambda script: sandbox.run(["python", "-c", script]).__dict__)
