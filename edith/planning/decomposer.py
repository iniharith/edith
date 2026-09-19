"""Rule-based plan decomposition with explicit loop limits."""
from dataclasses import dataclass
from edith.core.state import TaskState

@dataclass(frozen=True)
class PlanStep:
    name: str
    depends_on: tuple[str, ...] = ()
    completed: bool = False

class DeterministicPlanner:
    def __init__(self, max_replans: int = 2) -> None:
        self.max_replans = max_replans

    def create(self, state: TaskState) -> list[PlanStep]:
        steps = [PlanStep("understand_goal")]
        if state.metadata.get("needs_web"):
            steps.extend([PlanStep("search_sources", ("understand_goal",)), PlanStep("verify_evidence", ("search_sources",))])
        if state.metadata.get("needs_permission"):
            steps.append(PlanStep("request_permission", ("understand_goal",)))
        steps.append(PlanStep("respond_or_act", tuple(step.name for step in steps)))
        state.metadata["plan"] = [step.name for step in steps]
        state.metadata["replans"] = 0
        return steps

    def replan(self, state: TaskState, failed_step: str) -> bool:
        replans = int(state.metadata.get("replans", 0))
        if replans >= self.max_replans:
            state.errors.append(f"replan limit reached after {failed_step}")
            return False
        state.metadata["replans"] = replans + 1
        state.metadata["last_failed_step"] = failed_step
        return True
