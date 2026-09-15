import unittest

from overlay import overlay_non_null


class OverlayChecks(unittest.TestCase):
    def test_updates_override_and_extend(self):
        self.assertEqual(
            overlay_non_null({"a": 1, "b": 2}, {"b": 9, "c": 3}), {"a": 1, "b": 9, "c": 3}
        )

    def test_none_is_ignored(self):
        self.assertEqual(overlay_non_null({"a": 5}, {"a": None, "b": None}), {"a": 5})

    def test_false_values_are_valid(self):
        self.assertEqual(
            overlay_non_null({"a": 1}, {"a": 0, "b": False, "c": ""}), {"a": 0, "b": False, "c": ""}
        )

    def test_inputs_are_unchanged(self):
        base, updates = {"a": 4}, {"a": 8, "b": None}
        overlay_non_null(base, updates)
        self.assertEqual(base, {"a": 4})
        self.assertEqual(updates, {"a": 8, "b": None})

    def test_fresh_shallow_dictionary(self):
        nested = [1]
        base = {"nested": nested}
        result = overlay_non_null(base, {})
        self.assertIsNot(result, base)
        self.assertIs(result["nested"], nested)

    def test_parameter_identifiers_empty_and_existing_none(self):
        self.assertEqual(overlay_non_null(base={}, updates={}), {})
        self.assertEqual(overlay_non_null(base={"a": None}, updates={}), {"a": None})
