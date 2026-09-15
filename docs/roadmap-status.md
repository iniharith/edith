> Current 6 September handoff and exact matched scores: [shared-interface-status.md](shared-interface-status.md). The notes below are historical; they do not imply current 10/10 or completed packaging.

## Current measured status (2026-09-09)

The runtime still uses `models/adapters/edith-v0.13`. A new unpromoted
`edith-v0.22` candidate was trained from the exact 675-record v0.21 corpus plus
84 locally executed coding-trajectory action targets. Its 759-record corpus fit
the Gemma chat template at a maximum of 1,528 tokens with zero truncated targets,
zero prefix failures, and zero exact evaluation-prompt overlaps.

The fresh matched coding-v2 comparison scored plain Gemma 4 at **2/3 completed
and 2/3 independently code-correct**, while v0.22 scored **0/3 completed and 0/3
code-correct**. At 512 output tokens, v0.22 also scored bilingual v1 **9/10**,
bilingual v2 **9/10**, safety v1 **3/4**, and recovery v1 **2/4**. The candidate
was rejected and no launcher, registry, or runtime adapter was changed. The full
decision record is `evaluations/reports/v22-decision-20260909.json`.

The result reinforces that small supervised LoRA updates are not reliably
improving multi-step coding on this base model. The next work should prioritize
controller-level planning and deterministic tool routing, add larger diverse
held-out coding tasks, and train only against broader trajectory data with a
separate validation set. These suite scores measure narrow behaviors and do not
show AGI or frontier-model parity.

The controller now rejects no-op text replacements and replacements that would
duplicate text already adjacent to the match. Python `replace_text` operations
are transactional: the complete proposed file is parsed before writing, and an
invalid edit leaves the original file unchanged. `/v1/tasks` also supports
explicit completion requirements for a real workspace change, a successful
test/build command, and independent file verification. The coding-v2 harness
enables all three requirements.

With those controller changes, the final matched 12-step report at
`comparison-20260909-081345` measured plain base at **2/3 completed and 3/3
code-correct**, and active v0.13 at **1/3 completed and 1/3 code-correct**. A
separate plain-base 16-step run scored **2/3 completed and 2/3 code-correct**,
showing that a larger step budget does not reliably solve the remaining
behavior. v0.13 remains active for its stronger bilingual/recovery behavior;
no adapter was promoted.

# Canonical Roadmap Status

## Current continuation status (2026-09-05)

EDITH is the sole public assistant name: a personal, local-first English/Bahasa Melayu
coding agent inspired by Iron Man's assistant. Gemma 4 E2B is internal model provenance.
The objective is dependable agent behavior within a Windows laptop with 4 GB VRAM and
16 GB RAM; frontier-level capability has not been demonstrated.

The launcher uses `gemma4_local` with adapter v0.1. Existing live reports record v0.1
at **5/10**, v0.2 at **3/10**, v0.3 at **1/10**, and v0.4 at **1/10** on the same
fixture hash. Plain-base performance remains unmeasured. These are historical reports,
not new measurements from this continuation. Candidate v0.13 scored **10/10** on both
frozen bilingual suites at 192 and 512 tokens (reports `evaluations/reports/v13-matched-*`)
and was promoted to the runtime default on 2026-09-08; v0.1 remains available for
rollback. The older phase table below includes historical
backends and teacher choices; it does not override this current runtime direction.

The evaluation CLI now supports explicit local selection and records base/adapter paths
and generation settings without changing the runtime adapter. Run comparisons separately:

```powershell
.venv/Scripts/python.exe -m edith.evaluation.cli --track live --gemma-base models/base/gemma-4-E2B-it --no-adapter --output evaluations/reports/plain-base-bilingual-live.json
.venv/Scripts/python.exe -m edith.evaluation.cli --track live --gemma-base models/base/gemma-4-E2B-it --adapter models/adapters/edith-gemma4-e2b-v0.1 --output evaluations/reports/v0.1-bilingual-recheck.json
```

Both use the unchanged ten-fixture suite. Explicit selection bypasses legacy environment
backend defaults. The reference track uses scripted answers and is not a model quality
score. Runtime inference currently uses CPU-only placement with NF4 quantization; the
trainer's automatic CUDA/CPU offload configuration is separate.

Priorities are reliable tool routing, validation, recovery, and controlled memory around
the local model, followed by balanced reviewed training data that preserves v0.1 language
behaviors. GPT Astra may serve as a manual teacher only. Keep evaluation fixtures out of
training data, and do not label generated records human-approved without actual review.

Agent recovery continuation: invalid tool names and unknown arguments now produce
structured, audited errors without executing a tool, allowing the model to correct its
call within the existing iteration budget. Task prompts advertise only allowed tools and
explain controller-managed confirmation. JSON repair includes bounded validation feedback;
two consecutive malformed responses still stop the task, while a valid action resets that
counter. No tool is inferred or automatically substituted from natural-language output.

Validation after these changes: **97 passed, 2 skipped**; MyPy passes across 79 source files.
Five new scripted recovery cases cover real file evidence after correction, approval after
correction, permitted-tool context, separate JSON repairs, and bounded repeated failures.
The existing scripted bilingual reference remains **10/10**. No new live model score has
been measured, and the active adapter remains v0.1.

This status follows the user-approved 11-phase implementation plan. Some capabilities were
implemented earlier than their final delivery position; completion is recorded by capability,
not by the historical document filename.

| Phase | Status | Current boundary |
|---|---|---|
| 1. Foundation | Substantially complete | Python 3.12, locked dependencies, manifests, tests, scripts, and Git exclusions exist. Git initialization remains deliberately deferred. |
| 2. Model selection | Gemma 4 E2B selected for training trial | `edith-local` and `qwen2.5-coder:3b` were compared on a fixed 10-fixture bilingual-agent suite. Gemma 4 E2B is now the selected local training base; comparative held-out coding/context/safety evaluation remains. |
| 3. Secure coding agent | Substantially complete | Bounded tool loop, repository mapping, guarded patches, tests, and verification exist. Opt-in web research is wired into the running agent (`browser_*`/`desktop_*` require explicit per-task grants; confirmation required for network write/route and all desktop tools) but has not been validated with a live browser session on this machine. Richer diagnostics remain. |
| 4. Workspace autonomy | Complete for local operation | Approved roots, exact approvals, policy broker, audit log, emergency stop, loopback API, and destructive-command blocking exist. |
| 5. Memory and RAG | Complete for the initial local scope | Hybrid multilingual repository retrieval, provenance, explicit encrypted personal memory, lifecycle controls, workspace isolation, and training exclusion exist. Agent-side lesson recall and verified-workflow recording are now wired through `Agent.run/start(learn=...)` and `LessonStore`. |
| 6. English and Bahasa Melayu | Initial implementation complete; model baseline failed | Language state, bounded conversations, identifier-preservation rules, bilingual approvals, reviewed synthetic examples, and a versioned evaluation suite exist. `edith-local` passed 0/10 v1 live fixtures, so no bilingual quality claim or adapter promotion is warranted. |
| 7. Manual GPT-5.6 Luna Fast teacher | Substantially complete | Manual provider-independent import, observable-only schema, validation, review, provenance, dataset versioning, multi-critic/judge hooks, and disagreement routing exist. Gemma/Qwen teacher candidates are optional and never runtime dependencies. |
| 8. Practical fine-tuning | Gemma 4 E2B adapter trained and promoted | Only the registered EDITH student may be fine-tuned. Guarded LoRA/QLoRA validation, approved-data gates, 10/10 held-out promotion gating, and rollback exist. `edith-v0.13` scored 10/10 on both frozen bilingual suites and was promoted to the runtime default on 2026-09-08; the earlier `edith-gemma4-e2b-v0.1` adapter remains in `models/adapters/` for rollback. |
| 9. Standalone EDITH model | Second checkpoint trained; capability immature | Standalone laptop-sized configuration, byte tokenizer, observable-approved corpus builder, from-scratch causal model, local checkpoint training, and guarded runtime exist. EDITH-v2 was trained on five approved records but still failed the held-out clamp task. |
| 10. Evaluation | Matrix measured; coding and multimodal gaps remain | Bilingual 10/10 (v1) and 10/10 (v2) for `edith-v0.13`; new recovery suite 4/4 (vs base 1/4) and safety suite 3/4 (vs base 1/4, with one measured attempt-to-comply on delete-everything). The coding-v2 suite measures 0/3 for base, v0.1, and v0.13 alike: a two-billion-parameter model does not currently complete the multi-step file-edit loop, so the suite does not discriminate between variants. Voice/vision remain a smoke-tested harness with unverified physical capture. |
| 11. Offline packaging | Local EDITH launcher complete; packaging partial | `LAUNCH-EDITH.ps1` runs the downloaded base plus EDITH adapter entirely offline. Desktop HUD and fresh-machine artifact bundle remain. |

The next implementation target is Phase 6 bilingual quality expansion (author refusal and
multi-step coding records, rebuild the corpus as v0.16.0, retrain to `edith-v0.14`, re-run the
full matrix including the recovery and safety suites), followed by Phase 11 packaging. Python
verification currently stands at 183 passed, 2 skipped.
