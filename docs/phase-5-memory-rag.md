# Phase 5: Memory and RAG

Phase 5 separates transient task state, repository knowledge, and explicit personal facts.
All retrieval operates locally by default and no memory is automatically admitted to a
training dataset.

## Memory types

### Working memory

The in-process `AgentSession` holds the current messages, plan, tool evidence, errors,
modified files, approvals, and verification status. It is not written to the personal
memory database. Task status remains available for local resume and inspection while the
process is alive.

### Repository memory

Each canonical approved workspace has a separate SQLite database under
`data/repositories/`. The database is bound to that workspace path and stores:

- file content sanitized by the central secret detector;
- file SHA-256, language, and size;
- parsed symbols and line numbers;
- FTS5 lexical search data;
- bounded chunks, line ranges, model identity, and normalized float32 vectors.

Search uses reciprocal-rank fusion over FTS5 and semantic results. Exact identifiers remain
strong through FTS5 while the local multilingual model handles paraphrases across English
and Bahasa Melayu. Every semantic result includes source path, content hash, line range,
retrieval method, score, and embedding model identity.

Repository indexes remain local plaintext. Files and chunks containing detected credentials
are redacted or excluded before persistence and embedding. Secret detection is heuristic and
does not replace repository hygiene.

### Personal memory

Personal memory is explicit-only. EDITH does not infer or save personal facts after a chat.
Records can be global or limited to one approved workspace and include:

- stable record ID and kind;
- explicit source and scope;
- creation/update timestamps;
- correction revision and superseded-record link;
- semantic retrieval score and model provenance;
- immutable `training_eligible = false` metadata.

Text and vectors are encrypted independently with Windows DPAPI for the current Windows user.
SQLite stores ciphertext plus non-sensitive operational metadata. Copying the database to a
different Windows account or machine does not make it decryptable. There is no recovery if
the Windows account's DPAPI keys are lost, so explicit decrypted exports must be protected
like any other sensitive document.

## Local embedding model

The production embedder is
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, pinned to commit
`e8f8c211226b894fcb81acc59f3b34ba3efd5f42` under Apache-2.0. Phase 5 uses the upstream
QUInt8 AVX2 ONNX artifact with attention-mask mean pooling and L2 normalization:

- CPU execution provider only;
- 384 dimensions;
- maximum 128 tokens per chunk;
- no PyTorch dependency;
- local file hash verification before every model load;
- no runtime model identifier that could trigger a download.

The tracked manifest is `models/manifests/multilingual-minilm-l12-v2.json`. Setup is the only
networked operation:

```powershell
.\INSTALL-EDITH-RAG.ps1
.\SETUP-EMBEDDING-MODEL.ps1
& .\.venv\Scripts\edith-embeddings.exe status
```

If the verified model is absent, repository retrieval remains lexical and personal-memory
retrieval is unavailable. There is no silent synthetic-vector fallback in production.

## Personal controls

```powershell
$env:EDITH_WORKSPACES = "C:\path\to\project"

& .\.venv\Scripts\edith-memory.exe add "Use pytest" --kind preference
& .\.venv\Scripts\edith-memory.exe add "Use pnpm here" `
  --kind instruction --scope workspace --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-memory.exe list --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-memory.exe correct MEMORY_ID --text "Use uv for Python"
& .\.venv\Scripts\edith-memory.exe export --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-memory.exe delete MEMORY_ID
& .\.venv\Scripts\edith-memory.exe delete --all
```

Corrections create a new revision and mark the previous record superseded. Exports are
decrypted JSONL and are confined to the approved workspace. Deletion uses SQLite
`secure_delete`; storage hardware, backups, or filesystem snapshots can still retain old
encrypted pages.

## Credentials

The local API bearer token is stored as `data/api-token.dpapi`, encrypted for the current
Windows user. Existing plaintext `data/api-token` files are migrated and removed on the next
server start or `edith-token` invocation.

```powershell
& .\.venv\Scripts\edith-token.exe
```

Model API keys supplied through environment variables are not persisted by EDITH.

## Privacy boundaries

- `--no-memory` disables interaction and personal-memory lookup/storage for CLI sessions.
- Legacy workspace interaction history is plaintext and disabled by default. It requires
  `EDITH_INTERACTION_HISTORY=true`; explicit encrypted personal memory is preferred.
- API requests can set `retain_memory` to `false`.
- Voice turns always disable agent memory independently of transcript-retention settings.
- Remote generation endpoints do not receive personal memory unless
  `EDITH_ALLOW_REMOTE_PERSONAL_MEMORY=true` is separately set.
- Personal memory has no import path into `TrainingRecord` or dataset builders.
- Retrieved content is labeled untrusted and cannot authorize tools or bypass policy.
