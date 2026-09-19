import unittest
from training.checkpoints import CheckpointMetadata
from training.config import TrainingConfig
from training.manifest import DatasetEntry, DatasetManifest

class TrainingFoundationTests(unittest.TestCase):
    def test_valid_manifest_is_accepted(self):
        manifest = DatasetManifest([DatasetEntry("docs", "data/docs", "CC-BY-4.0", "licensed", "https://example.test/docs", "sha256:abc")])
        manifest.validate()
    def test_undocumented_dataset_is_rejected(self):
        entry = DatasetEntry("unknown", "data/x", "", "review_pending", "", "")
        with self.assertRaises(ValueError):
            entry.validate()
    def test_training_config_enforces_random_init_and_ceiling(self):
        TrainingConfig().validate()
        with self.assertRaises(ValueError):
            TrainingConfig(initialization="pretrained").validate()
        with self.assertRaises(ValueError):
            TrainingConfig(maximum_parameters=4_000_000_001).validate()
    def test_checkpoint_requires_original_weights(self):
        metadata = CheckpointMetadata(1, "config", "data", "tokenizer")
        metadata.validate()
        with self.assertRaises(ValueError):
            CheckpointMetadata(1, "config", "data", "tokenizer", "external_model").validate()
