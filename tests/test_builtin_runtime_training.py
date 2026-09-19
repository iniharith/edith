import tempfile
import unittest
from model.config import ModelConfig
from model.smoke import RandomInitSmokeModel
from training.synthetic import run_smoke
from edith.runtime.service import EdithRuntime
from edith.core.state import TaskState

class BuiltinRuntimeTrainingTests(unittest.TestCase):
    def test_builtin_read_and_python_tools_execute(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = EdithRuntime.with_builtins(directory, f"{directory}/audit.jsonl")
            state = TaskState("tool task")
            listed = runtime.execute_tool(state, "list_files", {"relative": "."})
            self.assertTrue(listed["success"])
            executed = runtime.execute_tool(state, "run_python", {"script": "print('ok')"})
            self.assertTrue(executed["success"])
    def test_synthetic_training_smoke_is_reproducible(self):
        model = RandomInitSmokeModel.create(ModelConfig(), seed=3)
        result = run_smoke(model)
        self.assertEqual(result.initial_checksum, result.final_checksum)
        self.assertEqual(result.steps, 2)
