import unittest
from edith.core.state import Observation, TaskState

class TaskStateTests(unittest.TestCase):
    def test_observation_is_recorded(self):
        state = TaskState("find current facts")
        state.add_observation(Observation("web", {"title": "source"}, 0.8))
        self.assertEqual(len(state.observations), 1)
    def test_invalid_confidence_is_rejected(self):
        with self.assertRaises(ValueError):
            TaskState("x").add_observation(Observation("x", "bad", 1.1))
