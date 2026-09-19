# Training foundation

The training package currently contains contracts only. `DatasetManifest` requires a source URL, explicit license, content hash, and completed license review. `TrainingConfig` enforces random initialization and the 4B absolute ceiling. `CheckpointMetadata` prevents undocumented or externally initialized checkpoints from being treated as EDITH artifacts.

No dataset download, tokenizer training, model construction, pretraining, or checkpoint writing is implemented yet.
