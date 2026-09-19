import unittest
from model.profiles import EDITH_200M

class ModelProfileTests(unittest.TestCase):
    def test_200m_profile_is_in_requested_range(self):
        parameters = EDITH_200M.estimated_parameters()
        self.assertGreaterEqual(parameters, 100_000_000)
        self.assertLessEqual(parameters, 300_000_000)
