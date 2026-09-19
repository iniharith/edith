import unittest
from scripts.fetch_wikitext2 import BASE_URL, EXPECTED

class WikiTextFetcherTests(unittest.TestCase):
    def test_source_is_https_and_expected_files_are_fixed(self):
        self.assertTrue(BASE_URL.startswith("https://"))
        self.assertEqual(len(EXPECTED), 3)
        self.assertIn("wiki.train.raw", EXPECTED)
