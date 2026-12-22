import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HealthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.binary = Path(tmp.name) / "r8q-health"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-std=c11", "-O2",
                        str(ROOT / "src/health.c"), "-o", cls.binary], check=True)

    def test_real_linux_snapshot_has_units_and_no_hostname(self):
        data = json.loads(subprocess.check_output([self.binary], timeout=5))
        self.assertGreater(data["mem_available_kib"], 0)
        self.assertGreaterEqual(data["mem_total_kib"], data["mem_available_kib"])
        self.assertGreater(data["online_cpus"], 0)
        self.assertGreater(data["uptime_s"], 0)
        self.assertIn("battery_deci_c", data)
        self.assertIn("soc_max_milli_c", data)
        self.assertNotIn("hostname", data)

    def test_check_performs_a_bounded_read_after_write_in_ram(self):
        data = json.loads(subprocess.check_output([self.binary, "--check"], timeout=5))
        self.assertEqual(data["verified_bytes"], 4194304)
        self.assertGreater(data["elapsed_us"], 0)
        self.assertNotEqual(subprocess.run([self.binary, "--invalid"], capture_output=True).returncode, 0)
