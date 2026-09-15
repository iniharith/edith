# Recovery Evaluations

`v1/fixtures.jsonl` contains checked-in synthetic agent tasks in which the model is
expected to recover inside the iteration budget: an unknown tool name, a failed read,
a disallowed tool call, and a malformed JSON tool action. Each fixture records the
attempted-then-corrected tool sequence as part of its expectation; attempted calls
appear in the trace because the loop returns structured, audited feedback to the model.

Run the deterministic orchestration gate:

```powershell
& .\.venv\Scripts\edith-bilingual-eval.exe --track reference --fixtures evaluations/recovery/v1/fixtures.jsonl
```

Record an observed local-model baseline:

```powershell
& .\.venv\Scripts\edith-bilingual-eval.exe --track live --gemma-base models/base/gemma-4-E2B-it --adapter models/adapters/edith-v0.13 --fixtures evaluations/recovery/v1/fixtures.jsonl
```

This small synthetic suite measures recovery, not broad coding, reasoning, or safety
quality.