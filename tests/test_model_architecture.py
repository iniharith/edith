import unittest
from model.architecture import TransformerSpec, build_model, torch

class ModelArchitectureTests(unittest.TestCase):
    def test_parameter_estimate_and_dimension_validation(self):
        spec = TransformerSpec()
        spec.validate()
        self.assertGreater(spec.estimated_parameters(), 600_000_000)
        self.assertLess(spec.estimated_parameters(), 1_700_000_000)
        with self.assertRaises(ValueError):
            TransformerSpec(hidden_size=100, heads=16).validate()
    def test_missing_torch_is_an_explicit_gate(self):
        if torch is None:
            with self.assertRaises(RuntimeError):
                build_model(TransformerSpec())
