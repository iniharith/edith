# Phase 2 Agent State Machine

Phase 2 routes every production tool call through `ToolBroker`. The broker validates
arguments, applies the task contract and policy, checks emergency-stop state, consumes
an exact one-use approval when required, executes the structured tool, compares the
workspace before and after execution, and emits an audited `StructuredToolResult`.

Task states are:

```text
created -> running -> waiting_approval -> running
                   -> waiting_input -> running
                   -> verifying -> running/completed
                   -> completed/failed/cancelled/budget_exhausted
```

Terminal states cannot transition again. A final model action is rejected while files
remain unverified. Only recognizable successful test/build commands clear pending
mutation verification.

## Local API flow

Create a task with `POST /v1/tasks`. If the response is `waiting_approval`, retain the
exact `task_id` and `pending_approval.call_id`.

```text
POST /v1/tasks/{task_id}/approve
POST /v1/tasks/{task_id}/resume
GET  /v1/tasks/{task_id}
POST /v1/tasks/{task_id}/input
POST /v1/tasks/{task_id}/cancel
```

Approval creates a short-lived token bound to the task, call ID, tool, and canonical
arguments. Tokens are consumed once. The API keeps sessions only in memory in this
phase, so process restart invalidates active tasks and approvals.

## Remaining limits

- Active task checkpoints are not persisted across server restarts.
- A timed-out command kills its direct process, but descendant-process containment is
  not yet guaranteed on Windows.
- Workspace manifests use path, size, and modification time; they are evidence of
  change, not proof of semantic correctness.
- Build and test commands still run with the current Windows account permissions.
- The local model can fail to follow action schemas or exhaust its task budget.
