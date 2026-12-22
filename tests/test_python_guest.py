"""Exercise the persistence code without starting a server outside the VM."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "lab/guest/python-check"


class GuestApi(unittest.TestCase):
    def test_committed_job_survives_closing_the_file(self):
        code = runpy.run_path(str(SCRIPT))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.db"
            with self.assertRaises(RuntimeError):
                code["result"](path)
            self.assertFalse(path.exists())
            self.assertEqual(code["store_job"](path, 10000), 333383335000)
            self.assertEqual(code["result"](path), [(10000, 333383335000)])
            for n in (1.1, "1", True, -1, 0, 10001):
                with self.assertRaises(RuntimeError):
                    code["store_job"](path, n)
            self.assertEqual(code["result"](path), [(10000, 333383335000)])

    def test_gate_rejects_a_non_guest(self):
        code = runpy.run_path(str(SCRIPT))
        with patch.object(code["os"], "geteuid", return_value=0):
            with self.assertRaises(RuntimeError):
                code["main"]()


if __name__ == "__main__":
    unittest.main()
