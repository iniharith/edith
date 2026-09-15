# Coding completion investigation — 8 September 2026

The existing live reports `base-coding-v2-20260908.json` and
`v13-coding-v2-20260908.json` both score 0/3 overall. Inspecting their
`hidden_tests.passed` fields shows that each produced correct final code for
2/3 tasks. Their failures include premature clarification and exhausted agent
budgets. This evidence does not establish a model capability ceiling: code
correctness and agent completion are separate measurements.

The controller now supplies a current verification checklist after edits and
when rejecting a premature final answer. It distinguishes a passing post-edit
test/build command from independent file rereading. It requests only missing
evidence and explicitly allows rerunning tests after edits. It does not choose
fixture-specific commands, fabricate test results, change evaluation criteria,
or bypass tool permissions.

The new regression exercises an actual file edit, independent reread, rejected
premature final, actual Python test execution, and successful completion. This
uses a scripted model and proves controller behavior, not improved live-model
performance.

Live comparison after this change remains pending. The existing v0.16 training
process was confirmed active; its output directory contains files from an
earlier run alongside new checkpoints. Do not evaluate or promote that mutable
directory while training is writing it. Once training finishes, preserve the
receipt and evaluate a stable artifact against plain Gemma 4 with identical
generation settings and the same controller revision. Retain overall completion
and independent code-correctness scores separately. Do not treat the old reports
as measurements of this updated controller.
