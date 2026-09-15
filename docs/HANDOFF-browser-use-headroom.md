# Continue EDITH: Browser Use and Headroom

Implement the user's requested integrations in C:\Users\ROG\Documents\edith.
Neither integration is installed or connected yet. This file records the reviewed
integration direction, not a completion claim.

## Inspect first

Read applicable AGENTS.md and current code. Preserve other agents' changes.
Check running Python processes before starting any model job. A prompt A/B run may
still be active: scripts/measure_prompt_candidate.py, with progress in
evaluations/reports/prompt-ab-run.log and results in prompt-ab-<timestamp> folders.
Finish reporting that comparison separately; do not confound it with these changes.

## Sources to verify and use

- https://github.com/browser-use/browser-use
- https://github.com/headroomlabs-ai/headroom

Use the local open-source libraries, not their hosted agent offerings. Check exact
release APIs and dependency compatibility before installation. Trial dependencies
in a separate environment so CUDA PyTorch and the existing runtime remain intact.
Do not run account-wide agent wrapping, deployment, or configuration commands.

## Browser Use

Inspect src/edith/tools/browser.py and the agent tool dispatcher and permissions.
EDITH already uses Playwright with a fresh task browser context, URL validation,
request interception, observed element targets, cancellation, and blocked downloads.

Add Browser Use as an optional backend behind explicit configuration. Prefer its
browser interaction facilities under EDITH's existing controller. If its Agent is
used, build a local Gemma model bridge and enforce authorization at every action;
a top-level approval must not implicitly approve arbitrary nested browser actions.
Never silently select a cloud LLM. Avoid launching a second local model instance.
Keep browser content untrusted, preserve network restrictions through redirects,
and retain the stop control and cleanup on timeout, errors, and cancellation.

Test navigation, page reading, observed-element clicking and typing on controlled
fixtures, plus redirects, denied actions, stale elements, and cancellation. Then
measure a small live browser task with EDITH. Distinguish mock tests from real tests.

## Headroom

EDITH uses direct Transformers inference rather than an OpenAI API proxy, so use
Headroom's inline Python library. Verify the release's API rather than assuming
the README's GPT tokenizer example applies to Gemma.

Start with an optional, default-off compression path for large tool observations.
Preserve full originals and support bounded retrieval scoped to the task. Keep
system instructions, user requests, action schemas, approvals, identifiers needed
for edits, and verification evidence intact. Never grade success from compressed
text: the controller must retain and inspect the original structured tool results.
Do not add another GPU model by default. Verify offline behavior, CPU memory cost,
cache retention and cleanup, and fallback to original text if compression fails.

Benchmark actual Gemma token counts, latency, memory, and task accuracy with and
without compression. Include logs with rare errors, bilingual text, exact paths,
source identifiers, and original-content retrieval. Vendor savings figures are not
EDITH measurements. Enable only after measured benefit without required regressions.

## Constraints and completion

EDITH is the only public assistant name. Hardware: Windows, Python 3.12, RTX 3050
Laptop 4 GB VRAM, 16 GB RAM. Current comparison uses base
models/base/gemma-4-E2B-it and adapter models/adapters/edith-v0.13. Verify current
runtime configuration before changing anything; preserve model defaults.

Make minimal changes, add meaningful tests, run pytest, Ruff, and MyPy. Document
installation, optional dependencies, configuration, rollback, and exact measured
results. Do not claim frontier parity, guaranteed savings, or completed integration
from merely installing packages. Deliver working optional integrations and disclose
any remaining blockers. Do not train or promote adapters as part of this work.
