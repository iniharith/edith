import tempfile
import unittest
from edith.memory.store import JsonlMemoryStore
from edith.runtime.service import EdithRuntime
from edith.web.contracts import SearchResponse, WebSource
from edith.web.research import WebResearcher

class RuntimeProvider:
    def search(self, query, limit=5):
        return SearchResponse(query, (WebSource("https://source.test", "Source", "evidence", authority=1.0, freshness=1.0), WebSource("https://source2.test", "Source 2", "evidence", authority=.8, freshness=.8)))
    def retrieve(self, url):
        return WebSource(url, url)

class RuntimeServiceTests(unittest.TestCase):
    def test_current_request_runs_web_first_and_saves_experience(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = EdithRuntime(web=WebResearcher(RuntimeProvider()), memory=JsonlMemoryStore(directory))
            state = runtime.handle("What is the current policy?")
            self.assertEqual(state.status, "completed")
            self.assertEqual(len(state.citations), 2)
            self.assertEqual(len(runtime.memory.read("episodic")), 1)
    def test_action_request_waits_for_confirmation(self):
        state = EdithRuntime().handle("send a message")
        self.assertEqual(state.status, "waiting")
        self.assertTrue(state.safety_flags)
