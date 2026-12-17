"""Regression checks for the separate Windows folder trust boundary."""

from contextlib import closing
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from control_state import ControlState
from folder_operations import FolderOperations
from folder_paths import relative
from window_core import Rejected


OWNER = "a" * 64


class FolderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="operator-folder-check-", dir=os.environ["USERPROFILE"])
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.directory = root / "documents"
        self.directory.mkdir()
        profile = root / "profile"
        profile.mkdir()
        self.control = ControlState(profile)
        self.owner = OWNER
        self.operations = FolderOperations(self.control, lambda: self.owner)
        self.operations.grants.issue("sample", self.directory, ["create", "read", "browse", "edit"], OWNER, 1)

    def operation(self, name, path, expected="", text="", backup=""):
        return self.operations.execute("sample", name, (OWNER, time.time() + 60), path, ".", expected, text, backup, 0)

    def test_only_relative_supported_path_names(self):
        for name in ("../outside.txt", "x//file.txt", "C:" + "/outside.txt", "x\\outside.txt",
                     "stream.txt:other", "CON.txt", "x/../escaped.txt", ".operator-private.txt"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                relative(self.directory, name)

    def test_signed_folder_and_operation_are_required(self):
        self.assertEqual(self.operations.discover((OWNER, time.time() + 10))["folders"][0]["folder"], "sample")
        with self.assertRaisesRegex(Rejected, "folder_grant_unavailable"):
            self.operation("copy", "note.txt")
        self.owner = "b" * 64
        with self.assertRaisesRegex(Rejected, "verified_owner_connection_required"):
            self.operation("list", ".")
        self.owner = OWNER
        with self.assertRaisesRegex(Rejected, "verified_owner_connection_required"):
            self.operations.discover((OWNER, time.time() - 1))
        with closing(self.control.connect()) as db, db:
            raw = db.execute("SELECT payload FROM folder_grants").fetchone()[0]
            field = json.loads(raw)
            field["scopes"].append("move")
            db.execute("UPDATE folder_grants SET payload = ?", (json.dumps(field).encode(),))
        with self.assertRaisesRegex(Rejected, "folder_grant_unavailable"):
            self.operation("list", ".")

    def test_verified_edit_and_recovery_survive_new_worker(self):
        created = self.operation("create", "note.txt", text="original")
        with self.assertRaisesRegex(Rejected, "file_contents_changed"):
            self.operation("edit", "note.txt", expected="b" * 64, text="changed")
        edited = self.operation("edit", "note.txt", expected=created["sha256"], text="changed")
        self.operations = FolderOperations(ControlState(self.control.path.parent), lambda: self.owner)
        self.operation("restore", "note.txt", expected=edited["sha256"], backup=edited["backup_id"])
        self.assertEqual(self.operation("read", "note.txt")["text"], "original")
        with closing(self.control.connect()) as db:
            self.assertIn(("verified",), db.execute("SELECT state FROM folder_receipts").fetchall())

    def test_replaced_folder_stop_and_revocation_fail_closed(self):
        other = self.directory.with_name("original-folder")
        self.directory.rename(other)
        self.directory.mkdir()
        with self.assertRaisesRegex(Rejected, "folder_identity_changed"):
            self.operation("list", ".")
        self.directory.rmdir()
        other.rename(self.directory)
        self.control.stop(source="setup")
        with self.assertRaisesRegex(Rejected, "emergency_stopped"):
            self.operation("list", ".")
        self.assertTrue(self.control.reset(self.control.read()[0]))
        self.operations.grants.revoke("sample")
        with self.assertRaisesRegex(Rejected, "folder_grant_unavailable"):
            self.operation("list", ".")


if __name__ == "__main__":
    unittest.main(verbosity=2)
