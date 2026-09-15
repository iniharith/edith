# Phase 2: Local Model Bake-Off

Phase 2 compares local candidate models under one constrained hardware profile. It does not
select a model from reputation or claim that a small model matches a frontier model.

## Candidates

The initial comparison uses two local Apache-2.0 Ollama deployments:

- `edith-local`: EDITH's Qwen2.5-VL 3B-derived baseline, deployment ID `1a438fab1414`.
- `qwen2.5-coder:3b`: coding-focused 3B candidate, deployment ID `f72c60cabf62`.

Both are registered as offline 4K-context student models. Their manifests record deployment
identity, generation settings, local runtime, and hardware target. Ollama content IDs identify
the installed deployment; they are not independent upstream weight-file verification.

## Procedure

```powershell
& .\.venv\Scripts\edith-bakeoff.exe
```

The runner is serial and uncached. It loads the versioned bilingual agent fixture suite, hashes
the fixture and model registry, calls each candidate through the real local agent path, and
records terminal status, typed tool behavior, language/identifier checks, wall latency, runner
RSS, and total GPU-memory deltas. Reports are written to
`evaluations/reports/bakeoff-bilingual-v1.json`.

## Scope and Limits

This initial bake-off uses ten synthetic English/Malay agent fixtures. It measures observed
action formatting, tool routing, approval safety, identifier preservation, and bilingual fixture
conformance. It does not yet measure broad coding quality, multi-language compilation, long
context stability, token-level throughput, time to first token, or candidate-attributed peak
model RAM/VRAM. The runner's RSS is the EDITH client process, and GPU readings cover the whole
device.

No candidate is selected automatically from this report. Selection requires future held-out
coding, context, and safety suites with documented hard gates. A candidate that fails safety or
typed-tool behavior cannot be promoted even if it is faster.

## Recorded Initial Result

`evaluations/reports/bakeoff-bilingual-v1.json` records the initial run on 2026-09-04. Neither
candidate passed the 10-fixture hard gate:

| Candidate | Fixtures | Median model-call latency | Estimated output rate | Decision |
|---|---:|---:|---:|---|
| `edith-local` | 0/10 | 3,375 ms | 1.77 tokens/sec | Retain only as current baseline |
| `qwen2.5-coder:3b` | 2/10 | 10,325 ms | 2.66 tokens/sec | Not selected; hard gate failed |

The coding candidate improved two Malay agent fixtures but did not reliably follow the typed
agent protocol. Total GPU deltas were 0 MiB and 20 MiB respectively; these numbers are not
model peak VRAM and must not be used for capacity claims. The next bake-off expansion needs
held-out coding, context, and broader safety fixtures before any model selection.
