import unittest
from edith.core.state import TaskState
from edith.matrix.adapters import UiAction
from edith.matrix.mock_adapters import MockComputer, MockVision, MockVoice
from edith.personality.policy import choose_tone

class AdapterPersonalityTests(unittest.TestCase):
    def test_task_state_serializes(self):
        state = TaskState("hello")
        self.assertEqual(state.to_dict()["user_input"], "hello")
        self.assertIn("task_id", state.to_json())
    def test_mock_adapters_are_deterministic(self):
        computer = MockComputer()
        action = computer.propose(UiAction("click", {"x": 1, "y": 2}))
        self.assertTrue(action.requires_confirmation)
        self.assertEqual(MockVision().analyze(computer.observe())["elements"], [])
        self.assertEqual(MockVoice().receive_audio(b"audio"), "[mock transcription]")
    def test_humor_disabled_for_distress(self):
        self.assertFalse(choose_tone(distress=True).humor_allowed)
