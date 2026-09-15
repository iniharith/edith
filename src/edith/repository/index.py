from __future__ import annotations

import ast
import hashlib
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from edith.retrieval.embedding import Embedder, cosine, pack_vector, unpack_vector
from edith.security import contains_secret, redact

_SOURCE_EXTENSIONS = {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".css",
    ".go",
    ".h",
    ".hpp",
    ".html",
    ".java",
    ".js",
    ".json",
    ".jsx",
    ".kt",
    ".kts",
    ".md",
    ".php",
    ".ps1",
    ".py",
    ".rb",
    ".rs",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".xml",
    ".yaml",
    ".yml",
}
_SKIP_DIRECTORIES = {
    ".git",
    ".venv",
    ".pytest_cache",
    "__pycache__",
    "build",
    "dist",
    "model-cache",
    "node_modules",
}
_SENSITIVE_NAMES = {
    ".env",
    "api-token",
    "audit.jsonl",
    "credentials.json",
    "id_ed25519",
    "id_rsa",
    "secrets.json",
}
_SENSITIVE_SUFFIXES = {".db", ".key", ".p12", ".pem", ".pfx"}
_DECLARATION = re.compile(
    r"^\s*(?:export\s+)?(?:public\s+|private\s+|protected\s+|static\s+|async\s+)*"
    r"(?:class|interface|enum|struct|trait|function|func|fn|def)\s+([A-Za-z_$][\w$]*)"
)


@dataclass(frozen=True, slots=True)
class RepositorySummary:
    files_seen: int
    files_indexed: int
    files_updated: int
    files_removed: int
    symbols: int
    bytes_indexed: int
    truncated: bool


class RepositoryIndex:
    def __init__(self, database: Path, workspace: Path, embedder: Embedder | None = None) -> None:
        self.workspace = workspace.resolve(strict=True)
        self.database = database
        self.embedder = embedder
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database, timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS repository_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    path TEXT PRIMARY KEY,
                    sha256 TEXT NOT NULL,
                    language TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    content TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts
                USING fts5(path UNINDEXED, content, tokenize='unicode61');
                CREATE TABLE IF NOT EXISTS symbols (
                    path TEXT NOT NULL,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    line INTEGER NOT NULL,
                    signature TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS symbols_name ON symbols(name);
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    model_id TEXT NOT NULL,
                    dimension INTEGER NOT NULL,
                    UNIQUE(path, start_line, model_id)
                );
                CREATE INDEX IF NOT EXISTS chunks_path ON chunks(path);
                """
            )
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version < 2:
                columns = {
                    row["name"] for row in connection.execute("PRAGMA table_info(documents)")
                }
                if "secret_filtered" not in columns:
                    connection.execute(
                        "ALTER TABLE documents ADD COLUMN secret_filtered "
                        "INTEGER NOT NULL DEFAULT 0"
                    )
                connection.execute("DELETE FROM documents")
                connection.execute("DELETE FROM documents_fts")
                connection.execute("DELETE FROM symbols")
                connection.execute("DELETE FROM chunks")
                connection.execute("PRAGMA user_version = 2")
            existing = connection.execute(
                "SELECT value FROM repository_meta WHERE key = 'workspace'"
            ).fetchone()
            canonical = str(self.workspace)
            if existing and existing["value"] != canonical:
                raise ValueError("Repository index belongs to a different workspace")
            connection.execute(
                "INSERT OR REPLACE INTO repository_meta(key, value) VALUES ('workspace', ?)",
                (canonical,),
            )
            active_model = self.embedder.model_id if self.embedder else "disabled"
            stored_model = connection.execute(
                "SELECT value FROM repository_meta WHERE key = 'embedding_model'"
            ).fetchone()
            if stored_model and stored_model["value"] != active_model:
                connection.execute("DELETE FROM chunks")
                connection.execute("UPDATE documents SET sha256 = ''")
            connection.execute(
                "INSERT OR REPLACE INTO repository_meta(key, value) VALUES ('embedding_model', ?)",
                (active_model,),
            )

    @staticmethod
    def _language(path: Path) -> str:
        return {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".kt": "kotlin",
            ".kts": "kotlin",
            ".rs": "rust",
            ".go": "go",
            ".java": "java",
            ".cs": "csharp",
        }.get(path.suffix.lower(), path.suffix.lower().lstrip(".") or "text")

    def _files(self, maximum: int = 5_000) -> tuple[list[Path], bool]:
        files: list[Path] = []
        truncated = False
        for path in self.workspace.rglob("*"):
            if any(part in _SKIP_DIRECTORIES for part in path.parts):
                continue
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(self.workspace) or not resolved.is_file():
                continue
            if (
                resolved.name.lower() in _SENSITIVE_NAMES
                or resolved.suffix.lower() in _SENSITIVE_SUFFIXES
                or resolved.suffix.lower() not in _SOURCE_EXTENSIONS
            ):
                continue
            if resolved.stat().st_size > 500_000:
                continue
            files.append(resolved)
            if len(files) >= maximum:
                truncated = True
                break
        return files, truncated

    @staticmethod
    def _python_symbols(text: str) -> list[tuple[str, str, int, str]]:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []
        symbols: list[tuple[str, str, int, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                arguments = [argument.arg for argument in node.args.args]
                symbols.append(
                    (node.name, "function", node.lineno, f"{node.name}({', '.join(arguments)})")
                )
            elif isinstance(node, ast.ClassDef):
                symbols.append((node.name, "class", node.lineno, node.name))
        return symbols

    @staticmethod
    def _generic_symbols(text: str) -> list[tuple[str, str, int, str]]:
        symbols = []
        for line_number, line in enumerate(text.splitlines(), 1):
            match = _DECLARATION.match(line)
            if match:
                symbols.append((match.group(1), "declaration", line_number, line.strip()[:500]))
        return symbols

    @staticmethod
    def _chunks(
        text: str, lines_per_chunk: int = 60, overlap: int = 10
    ) -> list[tuple[int, int, str]]:
        lines = text.splitlines()
        chunks = []
        step = lines_per_chunk - overlap
        for start in range(0, len(lines), step):
            selected = lines[start : start + lines_per_chunk]
            if not selected:
                break
            content = "\n".join(selected).strip()
            if content and not contains_secret(content):
                chunks.append((start + 1, start + len(selected), content[:12_000]))
            if start + lines_per_chunk >= len(lines):
                break
        return chunks

    def refresh(self) -> RepositorySummary:
        files, truncated = self._files()
        current_paths = {path.relative_to(self.workspace).as_posix() for path in files}
        updated = 0
        byte_count = 0
        with self._lock, self._connect() as connection:
            existing = {
                row["path"]: row["sha256"]
                for row in connection.execute("SELECT path, sha256 FROM documents")
            }
            removed = set(existing) - current_paths
            for relative in removed:
                connection.execute("DELETE FROM documents WHERE path = ?", (relative,))
                connection.execute("DELETE FROM documents_fts WHERE path = ?", (relative,))
                connection.execute("DELETE FROM symbols WHERE path = ?", (relative,))
                connection.execute("DELETE FROM chunks WHERE path = ?", (relative,))
            for path in files:
                relative = path.relative_to(self.workspace).as_posix()
                data = path.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                byte_count += len(data)
                if existing.get(relative) == digest:
                    continue
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                language = self._language(path)
                secret_filtered = contains_secret(text)
                safe_text = redact(text) if secret_filtered else text
                symbols = (
                    self._python_symbols(safe_text)
                    if language == "python"
                    else self._generic_symbols(safe_text)
                )
                connection.execute(
                    "INSERT OR REPLACE INTO documents"
                    "(path, sha256, language, size, content, secret_filtered) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (relative, digest, language, len(data), safe_text, int(secret_filtered)),
                )
                connection.execute("DELETE FROM documents_fts WHERE path = ?", (relative,))
                connection.execute(
                    "INSERT INTO documents_fts(path, content) VALUES (?, ?)",
                    (relative, safe_text),
                )
                connection.execute("DELETE FROM symbols WHERE path = ?", (relative,))
                connection.executemany(
                    "INSERT INTO symbols(path, name, kind, line, signature) VALUES (?, ?, ?, ?, ?)",
                    [(relative, *symbol) for symbol in symbols],
                )
                connection.execute("DELETE FROM chunks WHERE path = ?", (relative,))
                chunks = self._chunks(text)
                if self.embedder and chunks:
                    vectors = self.embedder.embed([chunk[2] for chunk in chunks])
                    connection.executemany(
                        "INSERT INTO chunks(path, sha256, start_line, end_line, content, "
                        "embedding, model_id, dimension) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [
                            (
                                relative,
                                digest,
                                start,
                                end,
                                content,
                                pack_vector(vector),
                                self.embedder.model_id,
                                self.embedder.dimension,
                            )
                            for (start, end, content), vector in zip(chunks, vectors, strict=True)
                        ],
                    )
                updated += 1
            indexed = int(connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
            symbols_count = int(connection.execute("SELECT COUNT(*) FROM symbols").fetchone()[0])
        return RepositorySummary(
            files_seen=len(files),
            files_indexed=indexed,
            files_updated=updated,
            files_removed=len(removed),
            symbols=symbols_count,
            bytes_indexed=byte_count,
            truncated=truncated,
        )

    def find_symbols(self, query: str, limit: int = 30) -> list[dict[str, Any]]:
        query = query.strip()
        if not query:
            return []
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT path, name, kind, line, signature FROM symbols "
                "WHERE name LIKE ? ESCAPE '\\' ORDER BY name, path LIMIT ?",
                (f"%{escaped}%", max(1, min(limit, 100))),
            ).fetchall()
        return [dict(row) for row in rows]

    def lexical_search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        terms = re.findall(r"[A-Za-z0-9_]{2,}", query)[:12]
        if not terms:
            return []
        expression = " OR ".join(f'"{term}"' for term in terms)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT documents_fts.path, "
                "snippet(documents_fts, 1, '[', ']', ' ... ', 24) AS excerpt, "
                "bm25(documents_fts) AS score, documents.sha256 "
                "FROM documents_fts JOIN documents ON documents.path = documents_fts.path "
                "WHERE documents_fts MATCH ? "
                "ORDER BY score LIMIT ?",
                (expression, max(1, min(limit, 20))),
            ).fetchall()
        return [{**dict(row), "method": "lexical"} for row in rows]

    def semantic_search(
        self, query: str, limit: int = 8, minimum_score: float = 0.15
    ) -> list[dict[str, Any]]:
        if not self.embedder or not query.strip():
            return []
        query_vector = self.embedder.embed([query])[0]
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT path, sha256, start_line, end_line, content, embedding, dimension "
                "FROM chunks WHERE model_id = ?",
                (self.embedder.model_id,),
            ).fetchall()
        ranked = []
        for row in rows:
            score = cosine(query_vector, unpack_vector(row["embedding"], row["dimension"]))
            if score < minimum_score:
                continue
            ranked.append(
                {
                    "path": row["path"],
                    "sha256": row["sha256"],
                    "start_line": row["start_line"],
                    "end_line": row["end_line"],
                    "excerpt": row["content"][:2_000],
                    "score": score,
                    "method": "semantic",
                    "model_id": self.embedder.model_id,
                }
            )
        ranked.sort(key=lambda item: float(item["score"]), reverse=True)
        return ranked[: max(1, min(limit, 20))]

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        semantic = self.semantic_search(query, limit * 2)
        lexical = self.lexical_search(query, limit * 2)
        ranked: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
        for method_results in (semantic, lexical):
            for rank, result in enumerate(method_results, 1):
                key = (str(result["path"]), int(result.get("start_line", 0)))
                previous = ranked.get(key)
                previous_score = previous[0] if previous else 0.0
                ranked[key] = (previous_score + 1.0 / (60 + rank), result)
        return [
            {**result, "fusion_score": score}
            for score, result in sorted(ranked.values(), key=lambda item: item[0], reverse=True)[
                : max(1, min(limit, 20))
            ]
        ]

    def summary(self) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            languages = {
                row["language"]: row["count"]
                for row in connection.execute(
                    "SELECT language, COUNT(*) AS count FROM documents GROUP BY language"
                )
            }
            files = int(connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
            symbols = int(connection.execute("SELECT COUNT(*) FROM symbols").fetchone()[0])
            chunks = int(connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
        return {
            "workspace": str(self.workspace),
            "files": files,
            "symbols": symbols,
            "semantic_chunks": chunks,
            "embedding_model": self.embedder.model_id if self.embedder else None,
            "languages": languages,
        }

    @staticmethod
    def serialize(value: Any) -> str:
        if isinstance(value, RepositorySummary):
            value = asdict(value)
        import json

        return json.dumps(value, ensure_ascii=False, sort_keys=True)
