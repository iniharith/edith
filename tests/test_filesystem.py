import tempfile
import unittest
from pathlib import Path
from edith.tools.filesystem import WorkspaceFiles

class WorkspaceFilesTests(unittest.TestCase):
    def test_read_write_and_list_stay_in_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            files = WorkspaceFiles(directory)
            with self.assertRaises(PermissionError):
                files.write("note.txt", "hello")
            files.write("nested/note.txt", "hello", approved=True)
            self.assertEqual(files.read("nested/note.txt"), "hello")
            self.assertEqual(files.list_files(), ["nested\\note.txt"] if "\\" in str(Path(directory)) else ["nested/note.txt"])
    def test_escape_and_delete_are_blocked_without_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            files = WorkspaceFiles(directory)
            with self.assertRaises(PermissionError):
                files.read("../outside.txt")
            files.write("delete.txt", "x", approved=True)
            with self.assertRaises(PermissionError):
                files.delete("delete.txt")
            files.delete("delete.txt", approved=True)
            self.assertFalse(Path(directory, "delete.txt").exists())
