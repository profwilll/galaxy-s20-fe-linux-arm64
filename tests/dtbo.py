#!/usr/bin/env python3
"""Generate synthetic FDTs with dtc. No OEM firmware is required."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools/inspect_dtbo.py"


def tree(board):
    source = f'/dts-v1/; / {{ model = "R8Q private test"; qcom,board-id = <8 {board}>; }};'
    return subprocess.check_output(["dtc", "-I", "dts", "-O", "dtb"], input=source.encode())


def image(boards, make_tree=tree):
    body = bytearray()
    entries = bytearray()
    for board in boards:
        blob = make_tree(board)
        offset = 32 + len(boards) * 32 + len(body)
        entries += struct.pack(">8I", len(blob), offset, 0, 0, 0, 0, 0, 0)
        body += blob
    header = struct.pack(">8I", 0xd7b7ab1e, 32 + len(entries) + len(body),
                         32, 32, len(boards), 32, 2048, 0)
    return bytearray(header + entries + body)


class TableTest(unittest.TestCase):
    def run_tool(self, data, index=3):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dtbo.img"
            path.write_bytes(data)
            out = subprocess.run([sys.executable, TOOL, path, "--index", str(index)],
                                 text=True, capture_output=True, timeout=10)
            self.assertEqual(path.read_bytes(), data)
            self.assertNotIn("private test", out.stdout + out.stderr)
            return out

    def test_index_is_not_revision(self):
        out = self.run_tool(image([0, 1, 3, 6]))
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["selected"]["index"], 3)
        self.assertEqual(data["selected"]["board_id_cells"], [8, 6])
        self.assertEqual(data["selected"]["header_rev"], 0)
        self.assertFalse(data["flash_authorized"])

    def test_truncation_unknown_version_offset_and_non_fdt_fail(self):
        data = image([6])
        for where, value in [(0, 0), (4, len(data)+1), (8, 0), (12, 0), (16, 0xffffffff),
                             (28, 42), (32, 0), (36, 0), (36, len(data)), (64, 0)]:
            corrupt = data.copy()
            struct.pack_into(">I", corrupt, where, value)
            with self.subTest(offset=where):
                self.assertNotEqual(self.run_tool(corrupt, index=0).returncode, 0)
        self.assertNotEqual(self.run_tool(data, index=1).returncode, 0)
        self.assertNotEqual(self.run_tool(data, index=-1).returncode, 0)


if __name__ == "__main__":
    unittest.main()
