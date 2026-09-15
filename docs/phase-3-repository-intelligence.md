# Phase 3 Repository Intelligence

Phase 3 adds a private, workspace-isolated repository index and stronger coding
verification. Index databases are stored under `data/repositories/`, never inside the
indexed project.

## Index commands

```powershell
$env:EDITH_WORKSPACES = "C:\path\to\project"

edith-index map --workspace $env:EDITH_WORKSPACES
edith-index summary --workspace $env:EDITH_WORKSPACES
edith-index symbols RepositoryIndex --workspace $env:EDITH_WORKSPACES
edith-index search "approval verification" --workspace $env:EDITH_WORKSPACES
```

The mapper supports common Python, JavaScript, TypeScript, Kotlin, Java, C#, Go,
Rust, C/C++, web, configuration, SQL, shell, and documentation files. Python symbols
come from `ast`; other languages use conservative declaration matching. This is not a
replacement for a full language server.

Files are incrementally keyed by SHA-256. Symlinks escaping the workspace, files over
500 KB, unsupported binary files, known credential names, private key formats,
databases, build outputs, virtual environments, and dependency directories are not
indexed. The initial limit is 5,000 files.

## Coding tools

- `map_repository`: incrementally refresh and summarize the index.
- `find_symbols`: locate declarations by name.
- `retrieve_context`: return ranked local FTS5 excerpts.
- `file_sha256`: inspect the current file version before editing.
- `apply_patch`: apply one or more exact replacements only if SHA-256 still matches.
- `verify_changes`: reread changed files and produce current hashes and sizes.

`apply_patch` writes a temporary sibling file and atomically replaces the target. It
rejects stale hashes, ambiguous replacements, sensitive files, path traversal, and
workspace escapes.

## Completion gate

After any observed mutation, EDITH cannot complete until both conditions hold:

1. A recognized test or build command succeeds without creating further changes.
2. `verify_changes` covers every observed changed file.

The API and CLI report changed files and verification evidence independently from the
model's prose. Failed tools are stored in task state, and later successful recovery is
reported as evidence.

## Measured local index

The Phase 3 smoke test indexed the EDITH workspace:

- 84 files
- 181,972 bytes scanned
- 260 Python symbols
- No truncation
- First refresh: 84 files updated
- Second refresh: 0 files updated

These numbers are repository-index measurements, not model intelligence scores.

## Limitations

- Phase 5 adds hybrid multilingual semantic retrieval while retaining SQLite FTS5 for exact
  identifiers.
- Non-Python symbol extraction is intentionally conservative and may miss declarations.
- File manifests use size and nanosecond modification time to detect command changes.
- Tests still execute with the current Windows account and are not OS-sandboxed.
- A passing test plus file reread is evidence, not a formal proof of correctness.
- The index remains local plaintext metadata and secret-filtered source excerpts. Phase 5
  encrypts personal memory, not repository source indexes.
