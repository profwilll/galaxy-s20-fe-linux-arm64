#!/usr/bin/env python3
"""Virtual Android v2 headers and synthetic FDTs. No phone or firmware needed."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import dtbo

TOOL = Path(__file__).resolve().parents[1] / "tools/inspect_boot.py"


def image(*, table=False, recovery=False, custom=None):
    page = 4096
    header = bytearray(page)
    kernel = b"K" * 5000
    ramdisk = b"R" * 430
    extra = b"test" if recovery else b""
    trees = custom if custom is not None else (
        dtbo.image([3, 6]) if table else dtbo.tree(3) + dtbo.tree(6))
    struct.pack_into("<8s10I", header, 0, b"ANDROID!", len(kernel), 0, len(ramdisk),
                     0, 0, 0, 0, page, 2, 0)
    header[64:82] = b"private-boot-args!"
    struct.pack_into("<IQIIQ", header, 1632, len(extra), 4 * page if recovery else 0,
                     1660, len(trees), 0)
    for data in (kernel, ramdisk, extra, trees):
        header.extend(data)
        header.extend(bytes(-len(data) % page))
    return header


class BootTest(unittest.TestCase):
    def run_tool(self, data, index=1, capacity=64):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "boot.img"
            path.write_bytes(data)
            out = subprocess.run([sys.executable, TOOL, path, "--dtb-index", str(index),
                                  "--partition-kib", str(capacity)], timeout=10,
                                 capture_output=True, text=True)
            self.assertEqual(data, path.read_bytes())
            self.assertEqual([path], list(Path(tmp).iterdir()))
            self.assertNotIn("private", out.stdout + out.stderr)
            return out

    def test_page_alignment_and_selected_dtb(self):
        for table, recovery in [(False, False), (True, True)]:
            result = self.run_tool(image(table=table, recovery=recovery) + b"unparsed footer")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["header_version"], 2)
            self.assertEqual(report["parts"]["dtb"]["offset"], (5 if recovery else 4) * 4096)
            self.assertEqual(report["parts"]["ramdisk"]["offset"], 3 * 4096)
            self.assertEqual(report["dtb"]["selected"]["board_id_cells"], [8, 6])
            self.assertEqual(report["dtb"]["entries"], 2)
            self.assertEqual(report["trailing_bytes"], 15)
            self.assertFalse(report["flash_authorized"])
            self.assertFalse(report["signature_verified"])

    def test_refuse_ambiguous_headers_tables_and_truncated_input(self):
        data = image()
        for where, value in [(0, 0), (8, 0), (16, 0xffffffff), (36, 1234), (40, 3),
                             (1632, 16), (1644, 1648), (1648, 0), (4 * 4096, 0),
                             (4 * 4096 + 4, 0xffffffff)]:
            corrupt = data.copy()
            struct.pack_into("<I", corrupt, where, value)
            with self.subTest(offset=where):
                self.assertNotEqual(self.run_tool(corrupt).returncode, 0)
        for truncated in (data[:400], data[:-1]):
            self.assertNotEqual(self.run_tool(truncated).returncode, 0)
        self.assertNotEqual(self.run_tool(data, capacity=16).returncode, 0)
        self.assertNotEqual(self.run_tool(data, index=2).returncode, 0)
        self.assertNotEqual(self.run_tool(data, index=-1).returncode, 0)


if __name__ == "__main__":
    unittest.main()
