import unittest
from evaluation.runner import BaselineEvaluator

class EvaluationTests(unittest.TestCase):
    def test_baseline_report_is_reproducible(self):
        report = BaselineEvaluator().run(lambda case: case.expected)
        self.assertEqual(report.pass_rate, 1.0)
        self.assertEqual(len(report.results), 3)
    def test_failed_case_is_counted(self):
        report = BaselineEvaluator().run(lambda case: "unknown")
        self.assertEqual(report.pass_rate, 0.0)
