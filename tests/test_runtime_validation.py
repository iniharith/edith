import tempfile
import unittest
from edith.core.cell import CellRegistry
from edith.core.state import TaskState
from edith.core.validation import validate_arguments
from edith.matrix.cells import NamedCell
from edith.planning.runtime import MatrixRuntime
from edith.tools.executor import SafeToolExecutor
from edith.tools.registry import ToolRegistry

class RuntimeValidationTests(unittest.TestCase):
    def test_required_tool_arguments_are_validated(self):
        with self.assertRaises(ValueError):
            validate_arguments({}, {"required": ["query"]})
    def test_runtime_executes_cells_and_completes(self):
        cells = CellRegistry()
        cells.register(NamedCell("planner"))
        with tempfile.TemporaryDirectory() as directory:
            state = MatrixRuntime(cells, SafeToolExecutor(ToolRegistry(), f"{directory}/audit.jsonl")).run(TaskState("hello"), ("planner",))
        self.assertEqual(state.status, "completed")
    def test_runtime_stops_after_step_limit(self):
        cells = CellRegistry()
        cells.register(NamedCell("planner"))
        with tempfile.TemporaryDirectory() as directory:
            state = MatrixRuntime(cells, SafeToolExecutor(ToolRegistry(), f"{directory}/audit.jsonl"), max_steps=0).run(TaskState("hello"), ("planner",))
        self.assertEqual(state.status, "failed")
