import tempfile
import unittest
from edith.core.state import TaskState
from edith.memory.records import MemoryRecord
from edith.memory.store import JsonlMemoryStore
from edith.planning.loop import Planner
from edith.verification.contracts import Verifier

class IntegrationTests(unittest.TestCase):
    def test_planner_and_memory_round_trip(self):
        state = Planner().initialize(TaskState("record a lesson"))
        self.assertEqual(state.goals, ["record a lesson"])
        with tempfile.TemporaryDirectory() as directory:
            store = JsonlMemoryStore(directory)
            store.append(MemoryRecord("episodic", {"task_id": state.task_id}, reviewed=True))
            self.assertEqual(len(store.read("episodic")), 1)

    def test_verifier_rejects_uncited_claim(self):
        result = Verifier().verify_claim("unproven", [])
        self.assertFalse(result.verified)
