import unittest

from windowing import window_sums


class WindowSumsChecks(unittest.TestCase):
    def test_overlapping_windows(self):
        self.assertEqual(window_sums([4, -2, 7, 0, 3], 3), [9, 5, 10])

    def test_unit_windows(self):
        self.assertEqual(window_sums([0, -8, 5], 1), [0, -8, 5])

    def test_empty_and_oversize(self):
        self.assertEqual(window_sums([], 1), [])
        self.assertEqual(window_sums([2, 4], 3), [])

    def test_invalid_window(self):
        for size in (0, -1, -8):
            with self.subTest(size=size), self.assertRaises(ValueError):
                window_sums([], size)

    def test_input_is_unchanged(self):
        values = [8, 1, -3]
        self.assertEqual(window_sums(values, 3), [6])
        self.assertEqual(values, [8, 1, -3])

    def test_parameter_identifiers_and_floats(self):
        self.assertEqual(window_sums(values=[0.5, 1.5, -0.5], window_size=2), [2.0, 1.0])
