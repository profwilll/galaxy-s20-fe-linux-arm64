"""Only original package stanzas whose names and SHA256 pins match are staged."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools/offline-index.py"
FIRST = b"Package: one\nFilename: pool/o/one.deb\nSHA256: " + b"1" * 64 + b"\nDepends: two\n\n"
SECOND = b"Package: two\nFilename: pool/t/two.deb\nSHA256: " + b"2" * 64 + b"\n\n"


class IndexTest(unittest.TestCase):
    def sample(self, index, manifest):
        with tempfile.TemporaryDirectory() as path:
            original = Path(path) / "Packages"
            lock = Path(path) / "lock"
            original.write_bytes(index)
            lock.write_text(manifest)
            result = subprocess.run([sys.executable, TOOL, original, lock], timeout=10, capture_output=True)
            self.assertEqual(original.read_bytes(), index)
            return result

    def test_only_the_pinned_records_are_returned_verbatim(self):
        result = self.sample(FIRST + SECOND, "2" * 64 + "  two.deb\n")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, SECOND)

    def test_reject_different_missing_and_duplicate_packages(self):
        for index in (FIRST, SECOND + SECOND, SECOND.replace(b"2", b"3")):
            with self.subTest():
                result = self.sample(index, "2" * 64 + "  two.deb\n")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")
