import tempfile
import unittest
from pathlib import Path
from tokenizers import Tokenizer
from tokenizer.train import train_tokenizer
from training.data_pipeline import prepare_records

class DataTokenizerTrainingTests(unittest.TestCase):
    def test_cleaning_and_exact_deduplication(self):
        text = "This is a sufficiently long training record for EDITH."
        records = prepare_records([text, text, "short"])
        self.assertEqual(len(records), 1)
        self.assertEqual(len(records[0].content_hash), 64)
    def test_custom_tokenizer_trains_and_serializes(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory, "corpus.txt")
            corpus.write_text("EDITH researches the web.\nEDITH uses verified tools.\n", encoding="utf-8")
            output = train_tokenizer([corpus], Path(directory, "edith-tokenizer.json"), vocab_size=64)
            tokenizer = Tokenizer.from_file(str(output))
            self.assertGreater(len(tokenizer.encode("EDITH uses tools").ids), 0)
