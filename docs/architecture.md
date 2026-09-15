# Phase 1 Architecture

```text
CLI / loopback API
  -> validated configuration
  -> task contract and task manager
  -> policy engine and emergency stop
  -> bounded local agent
  -> structured workspace tools
  -> redacted audit evidence

Manual teacher import
  -> schema and provenance validation
  -> secret/injection/tool policy scan
  -> temporary-directory test process
  -> critic model job
  -> judge model job
  -> explicit human decision
  -> split JSONL dataset and checksummed manifest
  -> QLoRA dry-run plan
  -> held-out student evaluation
  -> promotion gate (not yet implemented)
```

All model jobs use one asynchronous queue lock. This prevents concurrent heavy model
loads on the 4 GB GPU. Cached outputs are keyed by model, prompt, and metadata.

GPT-5.6 Luna Fast has no endpoint in the registry. Its provider always rejects automatic
generation. Only validated observable records may enter the review pipeline.

## Phase 5 memory path

```text
user query
  -> transient AgentSession working memory
  -> workspace-bound SQLite FTS5 repository search
  -> verified local multilingual ONNX vector search
  -> hybrid ranked excerpts with source hashes and line ranges
  -> explicit-only DPAPI-encrypted personal memory retrieval
  -> untrusted context boundary
  -> local agent
```

Personal memory and API credentials are encrypted for the current Windows user. Repository
indexes are local plaintext with secret filtering. No runtime memory store feeds the training
pipeline automatically.
