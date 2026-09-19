"""Small dependency-free validation helpers for untrusted tool/state data."""
from typing import Any

def require_object(value: Any, name: str = "value") -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{name} must be an object")
    return value

def validate_arguments(arguments: dict[str, Any], schema: dict[str, Any]) -> None:
    required = schema.get("required", [])
    properties = schema.get("properties", {})
    missing = [key for key in required if key not in arguments]
    if missing:
        raise ValueError(f"missing required arguments: {', '.join(missing)}")
    for key, spec in properties.items():
        if key not in arguments or "type" not in spec:
            continue
        expected = {"string": str, "object": dict, "array": list, "boolean": bool, "number": (int, float)}.get(spec["type"])
        if expected and not isinstance(arguments[key], expected):
            raise TypeError(f"argument '{key}' has invalid type")
