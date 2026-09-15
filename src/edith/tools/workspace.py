from __future__ import annotations

import ast
import asyncio
import hashlib
import inspect
import json
import os
import re
import secrets
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from edith.repository import RepositoryIndex
from edith.security.fsguard import is_protected_target
from edith.security.recycle import recycle_to_bin


class ToolError(RuntimeError):
    pass


class WorkspaceTools:
    """Structured coding tools constrained to one approved workspace."""

    _COMMANDS = {
        "cargo",
        "dotnet",
        "go",
        "gradle",
        "gradlew",
        "gradlew.bat",
        "java",
        "javac",
        "node",
        "npm",
        "py",
        "pytest",
        "python",
        "tsc",
        "uv",
    }
    _BLOCKED_ARGS = {
        "install",
        "uninstall",
        "add",
        "remove",
        "publish",
        "login",
        "logout",
        "token",
        "upload",
        "deploy",
        "exec",
        "update",
        "ci",
        "i",
    }
    _SKIP_DIRS = {
        ".git",
        ".venv",
        "node_modules",
        "dist",
        "build",
        "__pycache__",
        ".pytest_cache",
    }
    _SENSITIVE_NAMES = {
        ".env",
        "api-token",
        "id_rsa",
        "id_ed25519",
        "credentials.json",
        "secrets.json",
    }
    _SENSITIVE_SUFFIXES = {".key", ".pem", ".pfx", ".p12"}

    def __init__(
        self,
        workspace: Path,
        timeout_seconds: int = 120,
        repository_index: RepositoryIndex | None = None,
    ) -> None:
        self.workspace = workspace.expanduser().resolve(strict=True)
        if not self.workspace.is_dir():
            raise ToolError("Workspace is not a directory")
        self.timeout_seconds = timeout_seconds
        self.repository_index = repository_index

    @staticmethod
    def schemas() -> list[dict[str, Any]]:
        return [
            {
                "name": "list_files",
                "description": "List workspace files matching a glob.",
                "arguments": {"pattern": "glob such as **/*.py"},
            },
            {
                "name": "list_folder",
                "description": (
                    "List the entries of one folder (absolute path or workspace-relative). "
                    "Any folder on this computer is reachable for reading."
                ),
                "arguments": {"path": "folder path"},
            },
            {
                "name": "file_info",
                "description": (
                    "Return type, size, modified time and SHA-256 of one file or folder. "
                    "Absolute paths are allowed."
                ),
                "arguments": {"path": "file or folder path"},
            },
            {
                "name": "read_file",
                "description": "Read a UTF-8 text file with numbered lines.",
                "arguments": {
                    "path": "path (workspace-relative or absolute)",
                    "start": 1,
                    "limit": 400,
                },
            },
            {
                "name": "search_text",
                "description": "Search workspace text files using a regular expression.",
                "arguments": {"pattern": "regular expression", "glob": "optional glob"},
            },
            {
                "name": "create_file",
                "description": "Create a new UTF-8 file; fails if it exists.",
                "arguments": {
                    "path": "path (workspace-relative or absolute)",
                    "content": "complete content",
                },
            },
            {
                "name": "create_directory",
                "description": "Create one new directory.",
                "arguments": {"path": "path (workspace-relative or absolute)"},
            },
            {
                "name": "replace_text",
                "description": "Replace exactly one matching text block in a UTF-8 file.",
                "arguments": {
                    "path": "path (workspace-relative or absolute)",
                    "old": "exact old text",
                    "new": "replacement",
                },
            },
            {
                "name": "delete_file",
                "description": (
                    "Delete one file. Uses the Windows Recycle Bin by default; "
                    "a permanent deletion is a separate explicit choice."
                ),
                "arguments": {"path": "file path", "permanent": False},
            },
            {
                "name": "delete_directory",
                "description": (
                    "Delete one directory. Uses the Windows Recycle Bin by default; "
                    "permanent deletion only works for empty directories."
                ),
                "arguments": {"path": "directory path", "permanent": False},
            },
            {
                "name": "rename_or_move",
                "description": "Rename or move a file or directory to a new path.",
                "arguments": {"source": "existing path", "destination": "new path"},
            },
            {
                "name": "run_command",
                "description": "Run an allowlisted development command without a shell.",
                "arguments": {
                    "program": "executable",
                    "args": ["argument"],
                    "cwd": "relative directory",
                },
            },
            {
                "name": "git_inspect",
                "description": "Run a read-only Git inspection command.",
                "arguments": {"args": ["status", "--short"]},
            },
            {
                "name": "map_repository",
                "description": "Refresh and summarize the isolated local repository index.",
                "arguments": {},
            },
            {
                "name": "find_symbols",
                "description": "Find syntax-aware declarations in the repository index.",
                "arguments": {"query": "symbol name", "limit": 30},
            },
            {
                "name": "retrieve_context",
                "description": "Retrieve relevant indexed source excerpts.",
                "arguments": {"query": "search terms", "limit": 8},
            },
            {
                "name": "apply_patch",
                "description": "Apply exact replacements if the file SHA-256 still matches.",
                "arguments": {
                    "path": "relative path",
                    "expected_sha256": "hash returned by file_sha256",
                    "replacements": [{"old": "exact text", "new": "replacement"}],
                },
            },
            {
                "name": "file_sha256",
                "description": "Return the current SHA-256 of an approved text file.",
                "arguments": {"path": "relative path"},
            },
            {
                "name": "verify_changes",
                "description": "Independently reread changed files and report their hashes.",
                "arguments": {"paths": ["relative path"]},
            },
        ]

    def _path(self, relative: str, *, existing: bool = True) -> Path:
        supplied = Path(relative)
        if not relative or supplied.is_absolute():
            raise ToolError("Path must be relative to the workspace")
        if ".." in supplied.parts:
            raise ToolError("Path escapes the approved workspace")
        candidate = self.workspace / relative
        try:
            resolved = candidate.resolve(strict=existing)
        except FileNotFoundError as exc:
            raise ToolError(f"Path does not exist: {relative}") from exc
        if not resolved.is_relative_to(self.workspace):
            raise ToolError("Path escapes the approved workspace")
        return resolved

    def _display(self, path: Path) -> str:
        """Prefer a short workspace-relative form; fall back to the absolute path."""
        try:
            return path.relative_to(self.workspace).as_posix()
        except ValueError:
            return str(path)

    def _resolve_any(self, raw: str, *, existing: bool = True, mutation: bool = False) -> Path:
        if not isinstance(raw, str) or not raw.strip():
            raise ToolError("Path must be a non-empty string")
        candidate = Path(raw).expanduser()
        if candidate.is_absolute():
            resolved = candidate.resolve(strict=existing)
        elif re.match(r"^[A-Za-z]:", raw):
            raise ToolError("Drive-relative paths are not supported")
        else:
            resolved = self._path(raw, existing=existing)
        if mutation:
            self._verify_mutable(resolved)
        return resolved

    @staticmethod
    def _verify_mutable(path: Path) -> None:
        if is_protected_target(path):
            raise ToolError(
                "This path is inside a protected Windows system location; "
                "EDITH will not create, move, rename, or delete it"
            )

    @staticmethod
    def _text(path: Path) -> str:
        if path.stat().st_size > 2_000_000:
            raise ToolError("File exceeds the 2 MB text-tool limit")
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("File is not UTF-8 text") from exc

    @classmethod
    def _sensitive(cls, path: Path) -> bool:
        return (
            path.name.lower() in cls._SENSITIVE_NAMES
            or path.suffix.lower() in cls._SENSITIVE_SUFFIXES
        )

    async def execute(self, name: str, arguments: dict[str, Any]) -> str:
        handlers: dict[str, Callable[..., str | Awaitable[str]]] = {
            "list_files": self.list_files,
            "list_folder": self.list_folder,
            "file_info": self.file_info,
            "read_file": self.read_file,
            "search_text": self.search_text,
            "create_file": self.create_file,
            "create_directory": self.create_directory,
            "replace_text": self.replace_text,
            "delete_file": self.delete_file,
            "delete_directory": self.delete_directory,
            "rename_or_move": self.rename_or_move,
            "run_command": self.run_command,
            "git_inspect": self.git_inspect,
            "map_repository": self.map_repository,
            "find_symbols": self.find_symbols,
            "retrieve_context": self.retrieve_context,
            "apply_patch": self.apply_patch,
            "file_sha256": self.file_sha256,
            "verify_changes": self.verify_changes,
        }
        handler = handlers.get(name)
        if handler is None:
            raise ToolError(f"Unknown tool: {name}")
        result = handler(**arguments)
        if inspect.isawaitable(result):
            return await result
        return result

    def list_files(self, pattern: str = "**/*") -> str:
        results = []
        for path in self.workspace.glob(pattern):
            if any(part in self._SKIP_DIRS for part in path.parts):
                continue
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                continue
            if (
                resolved.is_relative_to(self.workspace)
                and resolved.is_file()
                and not self._sensitive(resolved)
            ):
                results.append(path.relative_to(self.workspace).as_posix())
            if len(results) >= 500:
                break
        return "\n".join(sorted(results)) or "No files found."

    def read_file(self, path: str, start: int = 1, limit: int = 400) -> str:
        target = self._resolve_any(path)
        if not target.is_file():
            raise ToolError("Path is not a file")
        if self._sensitive(target):
            raise ToolError("Sensitive files require explicit credential authorization")
        start = max(1, int(start))
        limit = max(1, min(1_000, int(limit)))
        lines = self._text(target).splitlines()
        selected = lines[start - 1 : start - 1 + limit]
        return "\n".join(f"{number}: {line}" for number, line in enumerate(selected, start))

    def search_text(self, pattern: str, glob: str = "**/*") -> str:
        try:
            expression = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"Invalid regular expression: {exc}") from exc
        matches = []
        for path in self.workspace.glob(glob):
            if any(part in self._SKIP_DIRS for part in path.parts):
                continue
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                continue
            if (
                not resolved.is_relative_to(self.workspace)
                or not resolved.is_file()
                or self._sensitive(resolved)
            ):
                continue
            try:
                text = self._text(resolved)
            except (ToolError, OSError):
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if expression.search(line):
                    relative = path.relative_to(self.workspace).as_posix()
                    matches.append(f"{relative}:{number}: {line[:500]}")
                    if len(matches) >= 500:
                        return "\n".join(matches)
        return "\n".join(matches) or "No matches found."

    def create_file(self, path: str, content: str) -> str:
        target = self._resolve_any(path, existing=False, mutation=True)
        if target.exists():
            raise ToolError("File already exists")
        if not target.parent.is_dir():
            raise ToolError("Parent directory does not exist")
        target.write_text(content, encoding="utf-8", newline="")
        return f"Created {self._display(target)} ({len(content)} characters)."

    def create_directory(self, path: str) -> str:
        target = self._resolve_any(path, existing=False, mutation=True)
        if target.exists():
            raise ToolError("Directory already exists")
        parent = target.parent
        if not parent.is_dir():
            raise ToolError("Parent directory does not exist")
        target.mkdir()
        return f"Created directory {self._display(target)}."

    def replace_text(self, path: str, old: str, new: str) -> str:
        if not old:
            raise ToolError("Old text must not be empty")
        if old == new:
            raise ToolError("Replacement must change the matched text")
        target = self._resolve_any(path, mutation=True)
        text = self._text(target)
        count = text.count(old)
        if count != 1:
            raise ToolError(f"Expected exactly one match, found {count}")
        updated = text.replace(old, new, 1)
        if target.suffix.casefold() == ".py":
            try:
                ast.parse(updated, filename=target.name)
            except SyntaxError as exc:
                location = f"line {exc.lineno}" if exc.lineno else "an unknown line"
                raise ToolError(
                    f"Replacement would make Python invalid at {location}: {exc.msg}"
                ) from exc
        target.write_text(updated, encoding="utf-8", newline="")
        return f"Updated {self._display(target)}."

    def _index(self) -> RepositoryIndex:
        if self.repository_index is None:
            raise ToolError("Repository indexing is not configured for this agent")
        return self.repository_index

    def map_repository(self) -> str:
        index = self._index()
        refresh = index.refresh()
        return index.serialize({"refresh": asdict(refresh), "repository": index.summary()})

    def find_symbols(self, query: str, limit: int = 30) -> str:
        index = self._index()
        return index.serialize(index.find_symbols(query, limit))

    def retrieve_context(self, query: str, limit: int = 8) -> str:
        index = self._index()
        return index.serialize(index.search(query, limit))

    def file_sha256(self, path: str) -> str:
        target = self._resolve_any(path)
        if self._sensitive(target):
            raise ToolError("Sensitive files require explicit credential authorization")
        return hashlib.sha256(target.read_bytes()).hexdigest()

    def apply_patch(
        self, path: str, expected_sha256: str, replacements: list[dict[str, str]]
    ) -> str:
        target = self._resolve_any(path, mutation=True)
        if self._sensitive(target):
            raise ToolError("Sensitive files cannot be patched")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256):
            raise ToolError("expected_sha256 must be a 64-character hexadecimal digest")
        data = target.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        if not secrets.compare_digest(actual.lower(), expected_sha256.lower()):
            raise ToolError("File changed after inspection; refresh its hash before patching")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("File is not UTF-8 text") from exc
        if not replacements or len(replacements) > 50:
            raise ToolError("Patch requires between 1 and 50 replacements")
        for replacement in replacements:
            if set(replacement) != {"old", "new"} or not replacement["old"]:
                raise ToolError("Every replacement requires non-empty old text and new text")
            count = text.count(replacement["old"])
            if count != 1:
                raise ToolError(f"Patch expected one match but found {count}")
            text = text.replace(replacement["old"], replacement["new"], 1)
        temporary = target.with_name(f".{target.name}.{secrets.token_hex(8)}.edith.tmp")
        try:
            temporary.write_text(text, encoding="utf-8", newline="")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        result = {
            "path": self._display(target),
            "before_sha256": actual,
            "after_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "replacements": len(replacements),
        }
        return json.dumps(result, ensure_ascii=False, sort_keys=True)

    def verify_changes(self, paths: list[str]) -> str:
        if not paths or len(paths) > 100:
            raise ToolError("verify_changes requires between 1 and 100 paths")
        evidence = []
        for relative in sorted(set(paths)):
            target = self._path(relative, existing=False)
            if self._sensitive(target):
                raise ToolError(f"Cannot verify file: {relative}")
            if not target.exists():
                raise ToolError(f"Cannot verify file (does not exist): {relative}")
            if not target.is_file():
                raise ToolError(f"Cannot verify file: {relative}")
            evidence.append(
                {
                    "path": target.relative_to(self.workspace).as_posix(),
                    "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                    "bytes": target.stat().st_size,
                }
            )
        return json.dumps({"files": evidence}, ensure_ascii=False, sort_keys=True)

    def list_folder(self, path: str = ".") -> str:
        target = self._resolve_any(path, existing=True)
        if not target.is_dir():
            raise ToolError("Path is not a directory")
        entries = []
        try:
            with os.scandir(target) as scanner:
                for entry in scanner:
                    try:
                        stat = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        kind = "directory"
                    elif entry.is_file(follow_symlinks=False):
                        kind = "file"
                    else:
                        kind = "other"
                    entries.append(
                        {
                            "name": entry.name,
                            "kind": kind,
                            "size": stat.st_size,
                            "mtime": stat.st_mtime,
                        }
                    )
                    if len(entries) >= 1_000:
                        return json.dumps(
                            {
                                "path": str(target),
                                "truncated": True,
                                "entries": entries,
                            },
                            ensure_ascii=False,
                            sort_keys=True,
                        )
        except OSError as exc:
            raise ToolError(f"Could not list folder: {exc}") from exc
        return json.dumps(
            {
                "path": str(target),
                "truncated": False,
                "entries": sorted(entries, key=lambda item: item["name"].casefold()),
            },
            ensure_ascii=False,
            sort_keys=True,
        )

    def file_info(self, path: str) -> str:
        target = self._resolve_any(path, existing=True)
        stat = target.stat()
        info = {
            "path": str(target),
            "kind": "directory" if target.is_dir() else "file",
            "size": stat.st_size,
            "mtime": stat.st_mtime,
        }
        if target.is_file() and stat.st_size <= 2_000_000:
            info["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        return json.dumps(info, ensure_ascii=False, sort_keys=True)

    def delete_file(self, path: str, permanent: bool = False) -> str:
        target = self._resolve_any(path, existing=True, mutation=True)
        if not target.is_file():
            raise ToolError("Path is not a file")
        if permanent:
            target.unlink()
            return f"Permanently deleted {self._display(target)}."
        try:
            recycle_to_bin(target)
        except (OSError, RuntimeError) as exc:
            raise ToolError(
                f"Could not move {self._display(target)} to the Recycle Bin: {exc}. "
                "An explicit permanent deletion is required for this item."
            ) from exc
        return f"Moved {self._display(target)} to the Recycle Bin."

    def delete_directory(self, path: str, permanent: bool = False) -> str:
        target = self._resolve_any(path, existing=True, mutation=True)
        if not target.is_dir():
            raise ToolError("Path is not a directory")
        if permanent:
            try:
                target.rmdir()
            except OSError as exc:
                raise ToolError(
                    f"Permanent directory deletion requires an empty directory: {exc}. "
                    "Use the Recycle Bin path instead."
                ) from exc
            return f"Permanently deleted {self._display(target)}."
        try:
            recycle_to_bin(target)
        except (OSError, RuntimeError) as exc:
            raise ToolError(
                f"Could not move {self._display(target)} to the Recycle Bin: {exc}. "
                "An explicit permanent deletion is required for this item."
            ) from exc
        return f"Moved {self._display(target)} to the Recycle Bin."

    def rename_or_move(self, source: str, destination: str) -> str:
        src = self._resolve_any(source, existing=True, mutation=True)
        dest = self._resolve_any(destination, existing=False, mutation=True)
        if dest == src:
            raise ToolError("Source and destination are the same path")
        if dest.exists() and not dest.is_dir():
            raise ToolError("Destination already exists and is not a folder")
        if not dest.parent.is_dir():
            raise ToolError("Destination parent directory does not exist")
        try:
            shutil.move(str(src), str(dest))
        except (OSError, shutil.Error) as exc:
            raise ToolError(f"Could not rename or move {self._display(src)}: {exc}") from exc
        return f"Moved {self._display(src)} to {self._display(dest)}."

    async def run_command(self, program: str, args: list[str] | None = None, cwd: str = ".") -> str:
        args = [str(item) for item in (args or [])]
        executable = Path(program).name.lower()
        if program != Path(program).name:
            raise ToolError("Program must be an allowlisted command name, not a path")
        if executable not in self._COMMANDS:
            raise ToolError(f"Command is not allowlisted: {program}")
        if any(arg.lower() in self._BLOCKED_ARGS for arg in args):
            raise ToolError(
                "Package, publishing, deployment, and authentication commands "
                "require manual approval"
            )
        if executable in {"python", "py"} and "-c" in args:
            raise ToolError("Inline Python execution is not allowed")
        if executable == "node" and any(arg in {"-e", "--eval"} for arg in args):
            raise ToolError("Inline Node.js execution is not allowed")
        if any(Path(arg).is_absolute() or ".." in Path(arg).parts for arg in args):
            raise ToolError("Command arguments may not reference paths outside the workspace")
        # Models sometimes echo the advertised absolute workspace as cwd. It is
        # equivalent to '.', not permission to execute in another directory.
        if Path(cwd).is_absolute() and Path(cwd).resolve() == self.workspace:
            cwd = "."
        working_directory = self._path(cwd)
        if not working_directory.is_dir():
            raise ToolError("Command working directory is not a directory")
        try:
            process = await asyncio.create_subprocess_exec(
                program,
                *args,
                cwd=working_directory,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            raise ToolError(f"Could not start command: {exc}") from exc
        try:
            output, _ = await asyncio.wait_for(process.communicate(), timeout=self.timeout_seconds)
        except TimeoutError as exc:
            process.kill()
            await process.communicate()
            raise ToolError(f"Command timed out after {self.timeout_seconds} seconds") from exc
        text = output.decode("utf-8", errors="replace")[-30_000:]
        return json.dumps({"exit_code": process.returncode, "output": text}, ensure_ascii=False)

    async def git_inspect(self, args: list[str]) -> str:
        if not args or args[0] not in {"status", "diff", "log", "show", "branch", "rev-parse"}:
            raise ToolError("Only read-only Git inspection commands are supported")
        args = [str(item) for item in args]
        if any(Path(arg).is_absolute() or ".." in Path(arg).parts for arg in args[1:]):
            raise ToolError("Git arguments may not reference paths outside the workspace")
        forbidden = {"-c", "-o", "--output", "--ext-diff", "--exec"}
        if any(arg in forbidden or arg.startswith("--output=") for arg in args):
            raise ToolError("Unsafe Git inspection option")
        if args[0] == "branch" and any(
            arg not in {"-a", "-r", "-v", "-vv", "--all", "--remotes", "--show-current"}
            for arg in args[1:]
        ):
            raise ToolError("Git branch is limited to listing and showing the current branch")
        if args[0] in {"diff", "show", "log"}:
            args = [args[0], "--no-ext-diff", "--no-textconv", *args[1:]]
        return await self._run_git(["--no-pager", *args])

    async def _run_git(self, args: list[str]) -> str:
        environment = os.environ.copy()
        environment.update(
            {
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": "NUL",
                "GIT_EXTERNAL_DIFF": "",
            }
        )
        try:
            process = await asyncio.create_subprocess_exec(
                "git",
                *args,
                cwd=self.workspace,
                env=environment,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            raise ToolError(f"Could not start Git: {exc}") from exc
        output, _ = await process.communicate()
        return json.dumps(
            {
                "exit_code": process.returncode,
                "output": output.decode("utf-8", errors="replace")[-30_000:],
            },
            ensure_ascii=False,
        )
