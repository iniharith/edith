from dataclasses import dataclass, field
from typing import Any, Callable
from .permissions import PermissionLevel

@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    permission: PermissionLevel = PermissionLevel.SUGGEST
    external_effect: bool = False
    output_schema: dict[str, Any] = field(default_factory=dict)
    timeout_seconds: int = 30
    max_retries: int = 0
    safety_classification: str = "low"

class ToolRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._handlers: dict[str, Callable[..., Any]] = {}
    def register(self, spec: ToolSpec, handler: Callable[..., Any] | None = None) -> None:
        if spec.name in self._specs:
            raise ValueError(f"tool already registered: {spec.name}")
        self._specs[spec.name] = spec
        if handler:
            self._handlers[spec.name] = handler
    def spec(self, name: str) -> ToolSpec:
        return self._specs[name]
    def handler(self, name: str) -> Callable[..., Any] | None:
        return self._handlers.get(name)
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))
