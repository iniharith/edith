"""Bounded coordinator for independent Matrix cells and approved tools."""
from edith.core.cell import CellRegistry
from edith.core.state import TaskState, TaskStatus
from edith.logging import get_logger
from edith.tools.executor import SafeToolExecutor

class MatrixRuntime:
    def __init__(self, cells: CellRegistry, tools: SafeToolExecutor, max_steps: int = 8) -> None:
        self.cells = cells
        self.tools = tools
        self.max_steps = max_steps
        self.logger = get_logger("edith.runtime")

    def run(self, state: TaskState, cell_order: tuple[str, ...]) -> TaskState:
        state.status = TaskStatus.RUNNING
        for step, name in enumerate(cell_order):
            if step >= self.max_steps:
                state.errors.append("maximum runtime steps reached")
                state.status = TaskStatus.FAILED
                return state
            try:
                result = self.cells.get(name).run(state)
            except Exception as exc:
                state.errors.append(f"cell {name} failed: {type(exc).__name__}")
                state.status = TaskStatus.FAILED
                return state
            for observation in result.observations:
                state.add_observation(observation)
            state.proposals.extend(result.proposals)
            if not result.success:
                state.errors.append(f"cell {name}: {result.message}")
                state.status = TaskStatus.FAILED
                return state
        state.status = TaskStatus.COMPLETED
        return state
