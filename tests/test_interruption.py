"""Simulate loss of a writer by examining its inert files in a disposable directory."""
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "lab/guest/transaction"


class TransactionTest(unittest.TestCase):
    def setUp(self):
        self.fx = runpy.run_path(str(SCRIPT))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.original = Path(tmp.name) / "original"
        self.after = Path(tmp.name) / "detached"

    def test_recover_commit_ignore_pending_spill_and_commit_again(self):
        with self.fx["writer"](self.original):
            expected = self.fx["inspect"](self.original, resume=False)
            self.assertGreater(expected[1], 65536)
            # The writer is paused and no other process is using this fixture.
            shutil.copytree(self.original, self.after)
            self.assertEqual(self.fx["inspect"](self.after, resume=True), expected)
            with self.assertRaises(ValueError):
                self.fx["inspect"](self.after, resume=True)

    def test_require_open_writer_and_full_log(self):
        with self.fx["writer"](self.original):
            shutil.copytree(self.original, self.after)
            with self.assertRaises(ValueError):
                self.fx["inspect"](self.after, resume=False)
            with self.assertRaises(ValueError):
                self.fx["inspect"](self.original, resume=True)
        with self.assertRaises(ValueError):
            self.fx["inspect"](self.original, resume=True)

    def test_reject_missing_wal_tail(self):
        with self.fx["writer"](self.original):
            shutil.copytree(self.original, self.after)
        wal = self.after / "jobs.db-wal"
        with wal.open("r+b") as stream:
            stream.truncate(65536)
        with self.assertRaises(ValueError):
            self.fx["inspect"](self.after, resume=True)

    def test_emulated_guest_only_as_the_operator(self):
        check = self.fx["allowed"]
        flags = "r8q.lab r8q.interrupt_test"
        device = b"linux,dummy-virt\0"
        self.assertTrue(check(1000, flags, device))
        for user, cmdline, board in ((0, flags, device), (1000, "r8q.lab", device),
                                     (1000, flags, b"samsung,r8q\0"),
                                     (1000, flags + "=0", device)):
            self.assertFalse(check(user, cmdline, board))


if __name__ == "__main__":
    unittest.main()
