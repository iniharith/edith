import sys
import tempfile
import unittest
from pathlib import Path
from edith.tools.sandbox import SandboxPolicy, SandboxRunner

class SandboxTests(unittest.TestCase):
    def test_allowlisted_python_runs_without_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            runner = SandboxRunner(SandboxPolicy(Path(directory)))
            result = runner.run([sys.executable, "-c", "print('ok')"])
            self.assertTrue(result.allowed)
            self.assertEqual(result.return_code, 0)
            self.assertEqual(result.stdout.strip(), "ok")
    def test_unallowlisted_command_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            result = SandboxRunner(SandboxPolicy(Path(directory))).run(["cmd.exe", "/c", "echo unsafe"])
            self.assertFalse(result.allowed)
            self.assertIn("allowlisted", result.error)
    def test_timeout_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            runner = SandboxRunner(SandboxPolicy(Path(directory), timeout_seconds=1))
            result = runner.run([sys.executable, "-c", "import time; time.sleep(2)"])
            self.assertTrue(result.allowed)
            self.assertIn("timed out", result.error)
