"""Transparent deterministic executive controller for the prototype."""
from dataclasses import dataclass
import re
from edith.core.state import TaskState

@dataclass(frozen=True)
class Intent:
    name: str
    needs_web: bool
    needs_permission: bool
    confidence: float

CURRENT_MARKERS = ("current", "latest", "today", "recent", "price", "news", "weather", "now")
QUESTION_MARKERS = ("what", "when", "where", "who", "why", "how much", "is ")
ACTION_MARKERS = ("send", "delete", "purchase", "click", "open", "run", "change")

class ExecutiveController:
    def classify(self, user_input: str) -> Intent:
        text = user_input.lower()
        needs_web = any(marker in text for marker in (*CURRENT_MARKERS, *QUESTION_MARKERS))
        needs_permission = any(marker in text for marker in ACTION_MARKERS)
        name = "action" if needs_permission else "research" if needs_web else "conversation"
        return Intent(name, needs_web, needs_permission, 0.7 if name != "conversation" else 0.8)

    def prepare(self, state: TaskState) -> Intent:
        intent = self.classify(state.user_input)
        state.metadata["intent"] = intent.name
        state.metadata["needs_web"] = intent.needs_web
        state.metadata["needs_permission"] = intent.needs_permission
        state.metadata["intent_confidence"] = intent.confidence
        state.goals = state.goals or [state.user_input.strip()]
        return intent
