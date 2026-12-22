from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))

LOG = """R8Q_PSTORE_START
R8Q_VM_EXIT_INIT
[   2.000] Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000700
R8Q_PSTORE_START
R8Q_PREVIOUS_PANIC_FOUND
R8Q_PREVIOUS_CONSOLE_FOUND
R8Q_PSTORE_RECOVERED
"""


class PstoreTest(unittest.TestCase):
    def test_only_expected_reset_and_both_recovered_records_pass(self):
        from pstore import verify
        verify(LOG)
        for line in LOG.splitlines()[1:]:
            with self.subTest(marker=line), self.assertRaises(RuntimeError):
                verify(LOG.replace(line + "\n", "", 1))
        with self.assertRaises(RuntimeError):
            verify(LOG + LOG)
        with self.assertRaises(RuntimeError):
            verify(LOG.replace("Attempted to kill init!", "Unexpected crash"))
