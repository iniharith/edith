"""Workspace-confined file operations for the coding cell."""
from pathlib import Path

class WorkspaceFiles:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def resolve(self, relative: str) -> Path:
        candidate = (self.root / relative).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise PermissionError("path escapes workspace")
        return candidate

    def list_files(self, relative: str = ".") -> list[str]:
        base = self.resolve(relative)
        if not base.is_dir():
            raise NotADirectoryError(relative)
        return sorted(str(path.relative_to(self.root)) for path in base.rglob("*") if path.is_file())

    def read(self, relative: str) -> str:
        return self.resolve(relative).read_text(encoding="utf-8")

    def write(self, relative: str, content: str, *, approved: bool = False) -> None:
        if not approved:
            raise PermissionError("file writes require explicit approval")
        path = self.resolve(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def delete(self, relative: str, *, approved: bool = False) -> None:
        if not approved:
            raise PermissionError("file deletion requires explicit approval")
        path = self.resolve(relative)
        if path.is_file():
            path.unlink()
