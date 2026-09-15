from __future__ import annotations

from datetime import UTC, datetime

from edith.contracts import TaskContract, TaskState, TaskStatus
from edith.events import Event, EventBus


class TaskManager:
    _TERMINAL = {
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.BUDGET_EXHAUSTED,
    }
    _TRANSITIONS = {
        TaskStatus.CREATED: {
            TaskStatus.RUNNING,
            TaskStatus.CANCELLED,
            TaskStatus.BUDGET_EXHAUSTED,
        },
        TaskStatus.RUNNING: {
            TaskStatus.WAITING_APPROVAL,
            TaskStatus.WAITING_INPUT,
            TaskStatus.VERIFYING,
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.BUDGET_EXHAUSTED,
        },
        TaskStatus.WAITING_APPROVAL: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
        TaskStatus.WAITING_INPUT: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
        TaskStatus.VERIFYING: {
            TaskStatus.RUNNING,
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.BUDGET_EXHAUSTED,
        },
    }

    def __init__(self, events: EventBus | None = None) -> None:
        self._tasks: dict[str, TaskState] = {}
        self.events = events or EventBus()

    def create(self, contract: TaskContract) -> TaskState:
        state = TaskState(contract=contract)
        self._tasks[contract.task_id] = state
        self.events.publish(Event("task.created", contract.task_id))
        return state

    def get(self, task_id: str) -> TaskState:
        return self._tasks[task_id]

    def transition(self, task_id: str, status: TaskStatus) -> TaskState:
        state = self.get(task_id)
        if state.status == status:
            return state
        if state.status in self._TERMINAL or status not in self._TRANSITIONS[state.status]:
            raise ValueError(f"Invalid task transition: {state.status.value} -> {status.value}")
        state.status = status
        state.updated_at = datetime.now(UTC)
        self.events.publish(Event("task.status", task_id, {"status": status.value}))
        return state

    def advance(self, task_id: str) -> TaskState:
        state = self.get(task_id)
        if state.iteration >= state.contract.max_iterations:
            return self.transition(task_id, TaskStatus.BUDGET_EXHAUSTED)
        state.iteration += 1
        state.updated_at = datetime.now(UTC)
        return state
