import unittest

from line_endings import normalize_line_endings


class LineEndingsChecks(unittest.TestCase):
    def test_mixed_endings(self):
        self.assertEqual(normalize_line_endings("a\r\nb\rc\nd"), "a\nb\nc\nd")

    def test_crlf_does_not_double(self):
        self.assertEqual(normalize_line_endings("\r\n\r\n"), "\n\n")

    def test_whitespace_is_preserved(self):
        self.assertEqual(normalize_line_endings("  a\t\r  \t"), "  a\t\n  \t")

    def test_empty_and_existing_lf(self):
        self.assertEqual(normalize_line_endings(""), "")
        self.assertEqual(normalize_line_endings("x\n\ny\n"), "x\n\ny\n")

    def test_separate_cr_before_crlf(self):
        self.assertEqual(normalize_line_endings("\r\r\n\r"), "\n\n\n")

    def test_parameter_identifier_and_unicode(self):
        self.assertEqual(normalize_line_endings(text="café\rMelayu"), "café\nMelayu")
