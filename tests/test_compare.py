"""Compare independent probes without publishing their values."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools/compare_probes.py"
REPORT = {
    "schema": 1, "target_candidate": True, "flash_authorized": False,
    "properties": {"ro.product.model": "SM-G780G", "ro.boot.flash.locked": "1",
                   "ro.boot.verifiedbootstate": "green", "ro.bootloader": "G780GXXS3CVJ1"},
    "partitions": {"boot": {"block": "sda23", "kib": 65536},
                   "recovery": {"block": "sda24", "kib": 80756}},
    "logical": ["odm", "product", "system", "vendor"],
    "stock_config": {"USER_NS": "n"},
    "observations": {"battery_pct": "100", "wifi": "associated"}
}


class CompareTest(unittest.TestCase):
    def compare(self, after):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "before"
            second = Path(directory) / "after"
            first.write_text(json.dumps(REPORT))
            second.write_text(json.dumps(after))
            return subprocess.run([sys.executable, TOOL, first, second],
                                  capture_output=True, text=True, timeout=10)

    def test_only_reviewed_stable_fields_are_compared(self):
        changed = copy.deepcopy(REPORT)
        changed["observations"]["battery_pct"] = "97"
        result = self.compare(changed)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["flash_authorized"])

    def test_disclosing_values_or_overlooking_changes_is_unsafe(self):
        for key in ["properties", "partitions", "logical", "stock_config", "target_candidate"]:
            with self.subTest(field=key):
                changed = copy.deepcopy(REPORT)
                changed[key] = "sensitive value"
                result = self.compare(changed)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(changed[key], result.stdout + result.stderr)

    def test_lock_or_verified_boot_regressions_stop_the_check(self):
        for key, value in (("ro.boot.flash.locked", "0"), ("ro.boot.verifiedbootstate", "orange")):
            changed = copy.deepcopy(REPORT)
            changed["properties"][key] = value
            result = self.compare(changed)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)

    def test_changed_size_is_reported_as_a_section_only(self):
        changed = copy.deepcopy(REPORT)
        changed["partitions"]["boot"]["kib"] = 1234567
        result = self.compare(changed)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["changed_sections"], ["partitions"])
        self.assertNotIn("1234567", result.stdout)
