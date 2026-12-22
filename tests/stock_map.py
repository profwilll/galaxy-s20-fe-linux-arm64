#!/usr/bin/env python3
"""Wrap public LineageOS DTs in artificial boot and DTBO headers."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import boot
import dtbo
import test_stock_ap as ap

TOOL = Path(__file__).resolve().parents[1] / "tools/stock_map.py"
WORK = Path("/work")
REF = WORK / "reference"
TARGET = WORK / "kernel/sm8250-samsung-r8q-headless.dtb"


class StockComparison(unittest.TestCase):
    def simulate(self, dtb, overlays, *changes, success=True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel, table = root / "boot.img", root / "dtbo.img"
            kernel.write_bytes(dtb)
            table.write_bytes(overlays)
            options = {"--dtb-index": "0", "--dtbo-index": "3",
                       "--boot-kib": "65536", "--dtbo-kib": "10240"}
            options.update(changes)
            args = [sys.executable, TOOL, kernel, table, TARGET]
            for option, value in options.items():
                args.extend([option, value])
            result = subprocess.run(args, capture_output=True, text=True, timeout=240)
            self.assertEqual(kernel.read_bytes(), dtb)
            self.assertEqual(table.read_bytes(), overlays)
            self.assertEqual(set(root.iterdir()), {kernel, table})
            self.assertNotIn("private", result.stdout + result.stderr)
            if not success:
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout)
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    @staticmethod
    def overlays():
        return dtbo.image(["03", "03", "03", "06"],
                          lambda rev: (REF / f"kona-sec-r8q-eur-overlay-r{rev}.dtbo").read_bytes())

    def test_matches_direct_merge_using_the_selected_trees(self):
        base = (REF / "kona-v2.1.dtb").read_bytes()
        reference = json.loads((WORK / "memory-map.json").read_text())
        for data in (base + dtbo.tree(7), dtbo.image([base, dtbo.tree(7)], bytes)):
            report = self.simulate(boot.image(custom=data), self.overlays())
            self.assertFalse(report["flash_authorized"])
            self.assertFalse(report["signature_verified"])
            self.assertEqual(report["boot"]["dtb"]["selected"]["index"], 0)
            self.assertEqual(report["overlay"]["selected"]["index"], 3)
            self.assertEqual(report["overlay"]["selected"]["board_id_cells"], [8, 6])
            self.assertEqual(report["merged_sha256"], reference["reference"]["06"]["sha256"])
            self.assertEqual(report["differences"], reference["differences"]["06"])

    def test_standard_lz4_members_match_without_writing_firmware_files(self):
        base = boot.image(custom=(REF / "kona-v2.1.dtb").read_bytes())
        reference = json.loads((WORK / "memory-map.json").read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, sha = ap.package(root, ap.images(base, self.overlays()))
            original = path.read_bytes()
            cmd = [sys.executable, TOOL.with_name("stock_ap.py"), path, TARGET,
                   "--build", ap.BUILD, "--sha256", sha, "--dtb-index", "0", "--dtbo-index", "3",
                   "--boot-kib", "65536", "--dtbo-kib", "10240"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=360)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("private", result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["merged_sha256"], reference["reference"]["06"]["sha256"])
            self.assertEqual(report["differences"], reference["differences"]["06"])
            self.assertFalse(report["flash_authorized"])
            self.assertFalse(report["ap"]["full_kit_validated"])
            self.assertFalse(report["signature_verified"])
            self.assertTrue(report["ap"]["expected_sha256_matched"])
            self.assertTrue(report["ap"]["md5_matches"])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(root.iterdir()), [path])

    def test_wrong_indices_capacity_soc_and_plain_tree_fail(self):
        data = boot.image(custom=(REF / "kona-v2.1.dtb").read_bytes())
        table = self.overlays()
        for item in (("--dtb-index", "1"), ("--dtbo-index", "-1"),
                     ("--boot-kib", "8"), ("--dtbo-kib", "8")):
            self.simulate(data, table, item, success=False)
        self.simulate(boot.image(), table, success=False)
        self.simulate(data, dtbo.image([1, 2, 3, 6]), success=False)


if __name__ == "__main__":
    unittest.main()
