import unittest
from edith.core.state import TaskState
from edith.matrix.executive import ExecutiveController
from edith.planning.decomposer import DeterministicPlanner

class ExecutivePlanningTests(unittest.TestCase):
    def test_current_question_routes_to_web(self):
        state = TaskState("What is the latest price today?")
        intent = ExecutiveController().prepare(state)
        self.assertEqual(intent.name, "research")
        self.assertTrue(state.metadata["needs_web"])
    def test_external_action_requires_permission_plan(self):
        state = TaskState("send a message")
        ExecutiveController().prepare(state)
        steps = DeterministicPlanner().create(state)
        self.assertIn("request_permission", [step.name for step in steps])
    def test_replanning_is_bounded(self):
        state = TaskState("run task")
        planner = DeterministicPlanner(max_replans=1)
        self.assertTrue(planner.replan(state, "step"))
        self.assertFalse(planner.replan(state, "step"))
