"""Independent Matrix cell contracts and registry."""
from dataclasses import dataclass, field
from typing import Protocol
from .state import TaskState

@dataclass(frozen=True)
class CellResult:
    cell: str
    success: bool
    message: str = ""
    state_updates: dict = field(default_factory=dict)
    observations: tuple = ()
    proposals: tuple = ()

class MatrixCell(Protocol):
    name: str
    def run(self, state: TaskState) -> CellResult: ...

class CellRegistry:
    def __init__(self) -> None:
        self._cells: dict[str, MatrixCell] = {}
    def register(self, cell: MatrixCell) -> None:
        if cell.name in self._cells:
            raise ValueError(f"cell already registered: {cell.name}")
        self._cells[cell.name] = cell
    def get(self, name: str) -> MatrixCell:
        return self._cells[name]
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._cells))
