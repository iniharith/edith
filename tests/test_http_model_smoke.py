import os
import unittest
from model.config import ModelConfig
from model.smoke import RandomInitSmokeModel
from edith.web.http_provider import HttpSearchProvider

class HttpModelSmokeTests(unittest.TestCase):
    def test_unconfigured_search_fails_closed(self):
        provider = HttpSearchProvider(endpoint="")
        self.assertEqual(provider.search("test").sources, ())
    def test_random_init_is_reproducible_and_tiny_by_design(self):
        config = ModelConfig(parameter_count=600_000_000)
        first = RandomInitSmokeModel.create(config, seed=7)
        second = RandomInitSmokeModel.create(config, seed=7)
        self.assertEqual(first.checksum(), second.checksum())
        self.assertEqual(len(first.weights), 16)
