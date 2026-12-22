"""A clean e2fsck exit cannot replace an explicit journal-state check."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1] / "lab"


class VMStorageTest(unittest.TestCase):
    def inspect(self, state="clean", features="has_journal extent"):
        with tempfile.TemporaryDirectory() as directory:
            for name, script in (("dumpe2fs", 'printf "Filesystem features: %s\\nFilesystem state: %s\\n" "$FLAGS" "$STATE"'),
                                 ("e2fsck", 'test "$1" = -fn')):
                cmd = Path(directory) / name
                cmd.write_text("#!/bin/sh\n" + script + "\n")
                cmd.chmod(0o700)
            return subprocess.run([sys.executable, "-c", "import vm; vm.check_disk('test.ext4')"],
                                  cwd=LAB, capture_output=True, text=True, timeout=10,
                                  env=dict(os.environ, PATH=directory + ":" + os.environ["PATH"],
                                           FLAGS=features, STATE=state))

    def test_journal_replay_or_corruption_cannot_pass(self):
        self.assertEqual(self.inspect().returncode, 0)
        self.assertNotEqual(self.inspect(features="has_journal needs_recovery").returncode, 0)
        self.assertNotEqual(self.inspect(state="clean with errors").returncode, 0)
        self.assertNotEqual(self.inspect(features="extent").returncode, 0)
