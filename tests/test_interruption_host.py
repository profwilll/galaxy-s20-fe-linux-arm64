"""The drill may target only one copy of the VM's local disk."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

LAB = Path(__file__).resolve().parents[1] / "lab"
sys.path.insert(0, str(LAB))
import interruption
import vm
sys.path.pop(0)


class Disposable(unittest.TestCase):
    def test_never_allow_base_link_or_outside_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            work.mkdir()
            base = work / "base.ext4"
            base.touch()
            hard = work / "hard.ext4"
            os.link(base, hard)
            link = work / "sym.ext4"
            link.symlink_to(base)
            outside = Path(tmp) / "elsewhere.ext4"
            outside.touch()
            disk = work / "scratch.ext4"
            disk.touch()
            with patch.object(vm, "WORK", work), patch.object(vm, "BASE", base):
                interruption.disposable(disk)
                for path in (base, hard, link, outside, work, disk.with_suffix(".raw")):
                    with self.subTest(path=path), self.assertRaises(RuntimeError):
                        interruption.disposable(path)
                hard.unlink()
                with self.assertRaises(RuntimeError):
                    interruption.disposable(base)

    def test_helper_survives_even_if_unsynced_control_is_lost(self):
        digest = "a" * 64
        stable = digest + "  .transaction-test/transaction"
        original = digest + "  .transaction-test/control\n113"
        client = Mock()
        client.shell.side_effect = [stable, original]
        interruption.compare_fixture(client, digest, before=True)
        for output, status in [(original, "identical=1"), ("missing", "missing"),
                               ("b" * 64 + "  .transaction-test/control\n0", "size=0 identical=0")]:
            client.shell.side_effect = [stable, output]
            with redirect_stdout(io.StringIO()) as stream:
                interruption.compare_fixture(client, digest, before=False)
            self.assertIn(status, stream.getvalue())
        client.shell.side_effect = ["different"]
        with self.assertRaises(RuntimeError):
            interruption.compare_fixture(client, digest, before=False)
        client.shell.side_effect = [stable, "missing"]
        with self.assertRaises(RuntimeError):
            interruption.compare_fixture(client, digest, before=True)

    def test_accept_only_the_synthetic_record(self):
        token = "0" * 32
        self.assertEqual(interruption.record(token + " 100000"), (token, 100000))
        for text in (token, token + " -1", token + " 65536", token + " 100000 extra", "invalid 99999"):
            with self.assertRaises(RuntimeError):
                interruption.record(text)


if __name__ == "__main__":
    unittest.main()
