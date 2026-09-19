from enum import StrEnum

class PermissionLevel(StrEnum):
    OBSERVE = "observe"
    SUGGEST = "suggest"
    SANDBOX = "sandbox"
    CONFIRM = "confirm"
    TRUSTED_AUTOMATION = "trusted_automation"

EXTERNAL_EFFECT_LEVELS = {PermissionLevel.CONFIRM, PermissionLevel.TRUSTED_AUTOMATION}

def requires_confirmation(level: PermissionLevel, external_effect: bool) -> bool:
    return external_effect and level in EXTERNAL_EFFECT_LEVELS
