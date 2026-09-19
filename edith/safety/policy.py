from dataclasses import dataclass
from edith.core.state import ActionProposal
from edith.tools.permissions import PermissionLevel

@dataclass(frozen=True)
class SafetyDecision:
    allowed: bool
    needs_confirmation: bool
    reason: str

def evaluate(proposal: ActionProposal, emergency_stop: bool = False) -> SafetyDecision:
    if emergency_stop:
        return SafetyDecision(False, False, "emergency stop is active")
    if proposal.permission_level == PermissionLevel.OBSERVE:
        return SafetyDecision(True, False, "read-only observation")
    if proposal.permission_level in {PermissionLevel.CONFIRM, PermissionLevel.TRUSTED_AUTOMATION}:
        return SafetyDecision(False, True, "external or privileged action requires approval")
    return SafetyDecision(True, False, "non-external action within declared permission level")
