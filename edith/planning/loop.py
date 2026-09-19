from edith.core.state import TaskState, TaskStatus
from edith.logging import get_logger

class Planner:
    def __init__(self, max_steps: int = 8) -> None:
        self.max_steps = max_steps
        self.logger = get_logger("edith.planner")

    def initialize(self, state: TaskState) -> TaskState:
        state.status = TaskStatus.RUNNING
        if not state.goals:
            state.goals.append(state.user_input.strip())
        self.logger.info("task_initialized:%s", state.task_id)
        return state

    def finish(self, state: TaskState, success: bool = True) -> TaskState:
        state.status = TaskStatus.COMPLETED if success else TaskStatus.FAILED
        return state
