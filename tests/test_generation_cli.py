import unittest
from pathlib import Path

class GenerationCliTests(unittest.TestCase):
    def test_generation_is_bounded_and_local(self):
        source = Path("scripts/generate.py").read_text(encoding="utf-8")
        self.assertIn("max_new_tokens <= 512", source)
        self.assertIn("model.load_state_dict", source)
        self.assertNotIn("requests", source)
