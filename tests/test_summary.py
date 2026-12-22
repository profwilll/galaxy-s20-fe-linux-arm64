import json
from pathlib import Path
import subprocess
import sys
import unittest

CMD = Path(__file__).resolve().parents[1] / "tools/summary.py"


def sample(n):
    return {"arch": "aarch64", "online_cpus": 8, "sample": n, "host_elapsed_s": (n - 1) * 60,
            "uptime_s": n * 60, "verified_bytes": 4194304, "elapsed_us": n * 1000,
            "wifi_associated": True, "usb_online": 1, "mem_available_kib": 300000,
            "soc_max_milli_c": None, "battery_deci_c": 310, "private": "never forward"}


class SummaryTest(unittest.TestCase):
    def command(self, rows):
        return subprocess.run([sys.executable, CMD, "--samples", "3", "--interval", "60"],
                              input="".join(json.dumps(r) + "\n" for r in rows), text=True,
                              capture_output=True, timeout=10)

    def test_exposes_only_counts_ranges_and_timing(self):
        result = self.command([sample(1), sample(2), sample(3)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("never forward", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["duration_s"], 120)
        self.assertEqual(data["ram"]["p95_us"], 3000)
        self.assertEqual(data["ram"]["median_us"], 2000)
        self.assertEqual(data["ram"]["total_mib"], 12)
        self.assertEqual(data["ranges"]["soc_max_milli_c"]["readings"], 0)

    def test_gaps_resets_or_bad_memory_are_never_passes(self):
        for rows in [[sample(1), sample(2)], [sample(1), sample(3), sample(3)],
                     [sample(1), sample(2), dict(sample(3), uptime_s=1)],
                     [sample(1), sample(2), dict(sample(3), host_elapsed_s=210)],
                     [sample(1), sample(2), dict(sample(3), verified_bytes=0)]]:
            with self.subTest():
                self.assertNotEqual(self.command(rows).returncode, 0)

    def test_disconnection_and_unknown_wifi_are_counted_separately(self):
        result = self.command([sample(1), dict(sample(2), wifi_associated=None),
                               dict(sample(3), wifi_associated=False, usb_online=0)])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["wifi"],
                         {"associated": 1, "not_associated": 1, "unknown": 1})
