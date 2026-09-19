import unittest
from edith.core.cell import CellRegistry
from edith.matrix.cells import INITIAL_CELL_NAMES, NamedCell
from edith.memory.records import MemoryRecord
from edith.safety.policy import evaluate
from edith.core.state import ActionProposal

class ContractTests(unittest.TestCase):
    def test_all_matrix_cells_can_be_registered_independently(self):
        registry = CellRegistry()
        for name in INITIAL_CELL_NAMES:
            registry.register(NamedCell(name))
        self.assertEqual(registry.names(), tuple(sorted(INITIAL_CELL_NAMES)))
    def test_memory_requires_supported_kind_and_valid_confidence(self):
        record = MemoryRecord("semantic", {"claim": "x"}, confidence=0.9)
        self.assertFalse(record.reviewed)
        with self.assertRaises(ValueError):
            MemoryRecord("unknown", {})
    def test_safety_requires_confirmation_for_privileged_action(self):
        proposal = ActionProposal("computer_control", "click", {}, "confirm")
        decision = evaluate(proposal)
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.needs_confirmation)
    def test_emergency_stop_blocks_everything(self):
        proposal = ActionProposal("coding", "run", {}, "sandbox")
        self.assertFalse(evaluate(proposal, emergency_stop=True).allowed)
