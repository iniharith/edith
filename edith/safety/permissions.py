"""Central permission decisions for tools and computer actions."""
from dataclasses import dataclass, field
from edith.tools.permissions import PermissionLevel

SENSITIVE_ACTIONS = frozenset({"send_message", "delete", "purchase", "account_change", "publish", "sensitive_access"})

@dataclass
class PermissionManager:
    default_level: PermissionLevel = PermissionLevel.SUGGEST
    trusted_actions: set[str] = field(default_factory=set)
    emergency_stop: bool = False

    def decide(self, action: str, requested: PermissionLevel | None = None) -> tuple[bool, str]:
        if self.emergency_stop:
            return False, "emergency stop is active"
        level = requested or self.default_level
        if action in SENSITIVE_ACTIONS and action not in self.trusted_actions:
            return False, "sensitive action requires confirmation or trusted allowlist"
        if level == PermissionLevel.OBSERVE:
            return True, "observe-only action"
        if level == PermissionLevel.SUGGEST:
            return False, "suggest-only action requires approval to execute"
        if level == PermissionLevel.TRUSTED_AUTOMATION and action not in self.trusted_actions:
            return False, "action is not in trusted allowlist"
        return True, f"allowed at {level.value} level"

    def stop(self) -> None:
        self.emergency_stop = True

    def reset_stop(self) -> None:
        self.emergency_stop = False
