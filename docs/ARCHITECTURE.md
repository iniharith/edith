# EDITH V2 scaffold

This repository implements Milestone A from `docs/EDITH_SPEC.md`. It is a contract-first scaffold, not a trained model or autonomous runtime.

## Decisions and assumptions

- Python 3.11+ is the initial orchestration language; core contracts use only the standard library.
- `TaskState` is the sole shared state envelope. Cells return explicit `CellResult` values and do not mutate other cells.
- Runtime model weights must be produced by EDITH training from random initialization. No pretrained weights or runtime LLM provider is an allowed dependency.
- Web search is represented as an adapter boundary; credentials, provider selection, retrieval, ranking, citation extraction, and prompt-injection filtering remain unfinished.
- Tool execution is deny-by-default in the configuration. Computer/browser actions must pass permission and safety checks and be audited before an adapter is enabled.
- Long-term memory is reviewed and provenance-aware. Ordinary runtime operation cannot update model weights.

## Layout

- `edith/core`: task state, cell contracts, registry
- `edith/matrix`: named capability-cell placeholders
- `edith/tools`: tool schemas and permission levels
- `edith/memory`: semantic, episodic, skill, preference, and experiment record format
- `edith/safety`: emergency-stop and approval decisions
- `conf/edith.toml`: baseline runtime/model/sandbox policy
- `tests`: independent contract tests

## Dependencies and hardware

The scaffold requires Python 3.11+ and has no runtime model or network dependency. Future training requires a documented dataset license manifest, tokenizer/training stack, accelerator memory sized for the selected 0.6B–1.7B candidate, and reproducible checkpoints. A 4B model is a research ceiling, not a current target. Exact GPU, storage, and training-time estimates are intentionally deferred until sequence length, tokenizer vocabulary, dataset size, and precision are selected.

## Unfinished components

Training/tokenizer pipeline, actual transformer implementation, web/search adapters, persistent storage, planner loop, sandbox worker, browser/computer adapters, vision, streaming ASR/TTS, emotion policy, connectors, benchmark suite, and production audit transport are not implemented yet.
