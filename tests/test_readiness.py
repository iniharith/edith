import tempfile
import unittest
from pathlib import Path
from edith.config import Settings
from edith.safety.secrets import redact
from evaluation.metrics import MetricResult
from training.config import TrainingConfig
from training.manifest import DatasetEntry, DatasetManifest
from training.pipeline import plan

class ReadinessTests(unittest.TestCase):
    def test_config_loads_toml_and_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "config.toml")
            path.write_text("[runtime]\nenvironment='test'\n", encoding="utf-8")
            self.assertEqual(Settings.from_toml(path).environment, "test")
        self.assertIn("[REDACTED]", redact("api_key=abc123"))
    def test_training_plan_is_gated_and_metrics_validate(self):
        manifest = DatasetManifest([DatasetEntry("x", "x", "MIT", "licensed", "https://example.test", "hash")])
        self.assertFalse(plan(TrainingConfig(), manifest).ready)
        self.assertTrue(plan(TrainingConfig(), manifest, hardware_approved=True).ready)
        MetricResult("web_accuracy", 0.5, 10).validate()
        with self.assertRaises(ValueError):
            MetricResult("unknown", 2, 1).validate()
