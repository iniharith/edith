"""Secret redaction for task records and structured logs."""
import re

_PATTERNS = (re.compile(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s,;]+"),)

def redact(value: str) -> str:
    result = value
    for pattern in _PATTERNS:
        result = pattern.sub(lambda match: match.group(1) + "=[REDACTED]", result)
    return result
