import tempfile
import unittest
from edith.experience.records import ExperienceRecord
from edith.memory.records import MemoryRecord
from edith.memory.store import JsonlMemoryStore

class MemoryExperienceTests(unittest.TestCase):
    def test_memory_search_and_review_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JsonlMemoryStore(directory)
            store.append(MemoryRecord("semantic", {"claim": "EDITH uses web search"}, reviewed=True))
            store.append(MemoryRecord("semantic", {"claim": "draft"}, reviewed=False))
            self.assertEqual(len(store.search("web search", reviewed_only=True)), 1)
    def test_experience_requires_review_for_skill_promotion(self):
        experience = ExperienceRecord("task", ["search"], ["source"], "success", lessons=["cite sources"])
        with self.assertRaises(ValueError):
            experience.promote_to_skill("research")
        experience.reviewed = True
        self.assertEqual(experience.promote_to_skill("research")["kind"], "skill")
