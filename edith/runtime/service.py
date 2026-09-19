"""Connect executive, planning, web, memory, tools, verification, and experience."""
from dataclasses import dataclass, field
from edith.core.state import TaskState, TaskStatus
from edith.experience.records import ExperienceRecord
from edith.matrix.executive import ExecutiveController
from edith.memory.store import JsonlMemoryStore
from edith.planning.decomposer import DeterministicPlanner
from edith.verification.contracts import Verifier
from edith.web.research import WebResearcher
from edith.tools.executor import SafeToolExecutor
from edith.tools.registry import ToolRegistry
from edith.tools.builtins import register_builtins

@dataclass
class EdithRuntime:
    web: WebResearcher | None = None
    memory: JsonlMemoryStore | None = None
    executive: ExecutiveController = field(default_factory=ExecutiveController)
    planner: DeterministicPlanner = field(default_factory=DeterministicPlanner)
    verifier: Verifier = field(default_factory=Verifier)
    tools: SafeToolExecutor | None = None

    @classmethod
    def with_builtins(cls, workspace: str, audit_path: str) -> "EdithRuntime":
        registry = ToolRegistry()
        register_builtins(registry, workspace)
        return cls(tools=SafeToolExecutor(registry, audit_path))

    def handle(self, user_input: str) -> TaskState:
        state = TaskState(user_input=user_input)
        self.executive.prepare(state)
        steps = self.planner.create(state)
        state.current_plan = [step.name for step in steps]
        state.pending_steps = list(state.current_plan)
        if state.metadata.get("needs_permission"):
            state.safety_flags.append("external action requires confirmation")
            state.status = TaskStatus.WAITING
            state.final_response = "I can prepare that action, but I need your confirmation before an external effect."
            return self._save(state, "permission required")
        if state.metadata.get("needs_web"):
            if self.web is None:
                state.errors.append("web provider is not configured")
                state.final_response = "I need a configured web provider to answer this current or factual request."
                state.status = TaskStatus.FAILED
                return self._save(state, "web provider unavailable")
            research = self.web.research(user_input)
            state.citations = [citation.__dict__ for citation in research.citations]
            state.metadata["research_warnings"] = list(research.warnings)
            state.metadata["citation_count"] = len(research.citations)
            state.metadata["evidence_verified"] = research.sufficient_evidence
            if not research.sufficient_evidence:
                state.safety_flags.append("insufficient web evidence")
            state.final_response = self._format_research(research)
        else:
            state.final_response = f"I understand the request: {user_input}"
        state.completed_steps = list(state.current_plan)
        state.pending_steps = []
        state.status = TaskStatus.COMPLETED
        return self._save(state, state.final_response or "completed")

    def execute_tool(self, state: TaskState, name: str, arguments: dict, approved: bool = False) -> dict:
        if self.tools is None:
            state.errors.append("tool executor is not configured")
            return {"success": False, "error": "tool executor is not configured"}
        result = self.tools.execute(name, arguments, approved=approved)
        state.tool_calls.append({"tool": name, "arguments": arguments})
        state.tool_results.append({"tool": name, "success": result.success, "error": result.error})
        return {"success": result.success, "value": result.value, "error": result.error}

    def resume_action(self, state: TaskState, tool: str, arguments: dict, approved: bool = False) -> TaskState:
        result = self.execute_tool(state, tool, arguments, approved)
        state.final_response = "Action completed." if result["success"] else f"Action was not completed: {result['error']}"
        state.status = TaskStatus.COMPLETED if result["success"] else TaskStatus.FAILED
        return self._save(state, state.final_response)

    def _format_research(self, research) -> str:
        if not research.citations:
            return "I could not find sufficient cited evidence."
        citations = " ".join(f"[{index}] {citation.title} ({citation.url})" for index, citation in enumerate(research.citations, 1))
        return f"I found {len(research.citations)} source(s) for '{research.query}'. Sources: {citations}"

    def _save(self, state: TaskState, outcome: str) -> TaskState:
        if self.memory is not None:
            self.memory.append(ExperienceRecord(state.task_id, state.current_plan, [outcome], state.status.value).to_memory_record())
        return state
