import unittest
from edith.web.contracts import SearchResponse, WebSource
from edith.web.research import WebResearcher

class ResearchProvider:
    def search(self, query, limit=5):
        return SearchResponse(query, (WebSource("https://a", "A", "claim a", authority=.9, freshness=.8), WebSource("https://b", "B", "claim b", authority=.7, freshness=.6)))
    def retrieve(self, url):
        return WebSource(url, url)

class WebResearchTests(unittest.TestCase):
    def test_research_returns_citations_and_requires_multiple_sources(self):
        result = WebResearcher(ResearchProvider()).research("current policy")
        self.assertTrue(result.sufficient_evidence)
        self.assertEqual(len(result.citations), 2)
        self.assertEqual(result.citations[0].url, "https://a")
    def test_insufficient_sources_are_reported(self):
        class OneSource(ResearchProvider):
            def search(self, query, limit=5):
                return SearchResponse(query, (WebSource("https://a", "A"),))
        result = WebResearcher(OneSource(), minimum_sources=2).research("claim")
        self.assertFalse(result.sufficient_evidence)
        self.assertIn("insufficient", result.warnings[0])
