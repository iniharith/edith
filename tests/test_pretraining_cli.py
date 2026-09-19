import unittest
from pathlib import Path

class PretrainingCliTests(unittest.TestCase):
    def test_pretraining_scripts_exist_and_are_bounded(self):
        source = Path("scripts/pretrain.py").read_text(encoding="utf-8")
        self.assertIn("steps <= 10000", source)
        self.assertIn("random_initialization", source)
