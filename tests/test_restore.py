"""Round-trip a generated git bundle and a live SQLite snapshot between blank folders."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "lab/guest/restore-check"


class RecoveryCheck(unittest.TestCase):
    def setUp(self):
        self.guest = runpy.run_path(str(SCRIPT))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "recovered"

    def test_live_snapshot_and_clean_git_history(self):
        body = self.guest["snapshot"]()
        sha = hashlib.sha256(body).hexdigest()
        self.assertFalse(self.path.exists())
        self.guest["recover"](self.path, body, sha)
        self.guest["confirm"](self.path)
        with self.assertRaises(FileExistsError):
            self.guest["recover"](self.path, body, sha)
        self.guest["confirm"](self.path)
        self.assertEqual({p.name for p in self.path.iterdir()}, {"project", "job.sqlite"})
        (self.path / "project/sample").write_text("wrong")
        with self.assertRaises(ValueError):
            self.guest["confirm"](self.path)

    def test_damage_cannot_publish_even_part_of_a_recovery(self):
        body = self.guest["snapshot"]()
        sha = hashlib.sha256(body).hexdigest()
        for damaged, digest in ((body[:-1], sha), (body, "f" * 64),
                                (b"{}", hashlib.sha256(b"{}").hexdigest()),
                                (body + b"x" * (1 << 20), sha)):
            with self.subTest(size=len(damaged)), self.assertRaises(ValueError):
                self.guest["recover"](self.path, damaged, digest)
            self.assertFalse(self.path.exists())
            self.assertFalse(list(self.path.parent.iterdir()))

    def test_database_from_a_different_commit_cannot_be_mixed_in(self):
        first = json.loads(self.guest["snapshot"]())
        second = json.loads(self.guest["snapshot"]())
        first["job.sqlite"] = second["job.sqlite"]
        for body in (first, {**first, "../unexpected": "x"}):
            data = json.dumps(body).encode()
            with self.assertRaises(ValueError):
                self.guest["recover"](self.path, data, hashlib.sha256(data).hexdigest())
            self.assertFalse(list(self.path.parent.iterdir()))

    def test_only_in_the_disposable_virtual_guest(self):
        target = self.guest["allowed"]
        for uid, args, board in ((0, "r8q.lab r8q.restore_test", b"linux,dummy-virt"),
                                 (1000, "r8q.lab", b"linux,dummy-virt"),
                                 (1000, "r8q.lab r8q.restore_test", b"samsung,r8q")):
            self.assertFalse(target(uid, args, board))
        self.assertTrue(target(1000, "r8q.lab r8q.restore_test", b"linux,dummy-virt\0"))
