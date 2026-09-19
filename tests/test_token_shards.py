import tempfile
import unittest
from pathlib import Path
from tokenizer.train import train_tokenizer
from training.token_shards import TokenShard, build_shards

class TokenShardTests(unittest.TestCase):
    def test_build_and_memory_map_shards(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory, "corpus.txt")
            corpus.write_text(("EDITH verifies sources and safely uses tools. " * 100), encoding="utf-8")
            tokenizer = train_tokenizer([corpus], Path(directory, "tokenizer.json"), vocab_size=128)
            manifest = build_shards(corpus, tokenizer, Path(directory, "shards"), validation_fraction=0.1)
            self.assertTrue(manifest.exists())
            batch = TokenShard(Path(directory, "shards/train.bin")).batch(0, 16)
            self.assertEqual(batch.shape[0], 17)
