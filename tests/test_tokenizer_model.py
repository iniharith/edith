import tempfile
import unittest
from model.config import ModelConfig
from tokenizer.edith_tokenizer import EdithTokenizer

class TokenizerModelTests(unittest.TestCase):
    def test_tokenizer_round_trip_is_deterministic(self):
        tokenizer = EdithTokenizer.default()
        first = tokenizer.encode("hello, EDITH!")
        self.assertEqual(first, tokenizer.encode("hello, EDITH!"))
        self.assertEqual(tokenizer.decode(first).split()[0], "<bos>")
        with tempfile.TemporaryDirectory() as directory:
            tokenizer.save(f"{directory}/vocab.json")
            self.assertEqual(first, EdithTokenizer.load(f"{directory}/vocab.json").encode("hello, EDITH!"))

    def test_model_config_rejects_non_random_or_oversized_models(self):
        ModelConfig().validate()
        with self.assertRaises(ValueError):
            ModelConfig(initialization="pretrained").validate()
        with self.assertRaises(ValueError):
            ModelConfig(parameter_count=4_000_000_001).validate()
