import tempfile
import unittest
import sys
from pathlib import Path
from edith.experiments.records import ExperimentRecord
from edith.experiments.runner import ExperimentRunner
from edith.tools.sandbox import SandboxPolicy, SandboxRunner
from edith.verification.contracts import Verifier

class ExperimentVerificationTests(unittest.TestCase):
    def test_experiment_requires_approval_and_can_be_reviewed(self):
        with tempfile.TemporaryDirectory() as directory:
            runner = ExperimentRunner(SandboxRunner(SandboxPolicy(Path(directory))))
            experiment = ExperimentRecord("does it run", ["execute"])
            self.assertFalse(runner.run(experiment, [sys.executable, "-c", "print('ok')"]).executed)
            result = runner.run(experiment, [sys.executable, "-c", "print('ok')"], approved=True)
            self.assertTrue(result.executed)
            self.assertTrue(runner.review(experiment, "it ran").reviewed)
    def test_verifier_detects_conflicting_claims(self):
        result = Verifier().compare_claims("rain", [{"claim": "rain"}, {"claim": "sun"}])
        self.assertFalse(result.verified)
        self.assertTrue(result.contradictions)
