"""A padded RAM extent can overlap another component even when file lengths fit."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))


class HandoffTest(unittest.TestCase):
    def test_current_arm64_header(self):
        from handoff import extent
        header = struct.pack("<II6Q4sI", 1, 2, 0, 0x1700000, 10, 0, 0, 0, b"ARMd", 64)
        self.assertEqual(extent(header, 0x1500000), 0x1700000)
        for offset, value in [(8, 1), (16, 0), (16, 0x1400000), (24, 11),
                              (24, 2), (24, 14), (24, 26), (32, 1), (56, 0)]:
            mutated = bytearray(header)
            struct.pack_into("<Q", mutated, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                extent(mutated, 0x1500000)
        with self.assertRaises(ValueError):
            extent(header[:-1], 0x1500000)

    def test_ram_ranges(self):
        from handoff import check
        maps = {"bootloader": (0x40000000, 40), "kernel": (0x40200000, 0x1500000),
                "initrd": (0x48000000, 0x100000), "dtb": (0x48200000, 0x100000)}

        def run(data):
            return check(data, 0x1500000, 0x1700000, 0x100000)

        run(maps)
        for mutation in ({"initrd": (0x41700000, 0x100000)}, {"initrd": (0x40000000, 0x100000)},
                         {"initrd": (0x48000000, 1)}, {"kernel": (0x40200008, 0x1500000)},
                         {"dtb": (0x48100001, 0x2000)}, {"dtb": (0x48080000, 0x100000)},
                         {"dtb": (0x48200000, 0x200001)}, {"dtb": (0x7f000000, 0x100000)},
                         {"unknown": (0, 1)}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                run(maps | mutation)
        with self.assertRaises(ValueError):
            run({name: row for name, row in maps.items() if name != "dtb"})

    def test_do_not_guess_when_qemu_format_changes(self):
        from handoff import ranges
        line = 'addr=0000000040200000 size=0x01700000 mem=ram name="/work/Image"'
        self.assertEqual(ranges(line, "/work/Image", "/work/early.cpio.gz"), {"kernel": (0x40200000, 0x1700000)})
        for invalid in [line + "\n" + line, line.replace("Image", "other"),
                        line.replace("0x01700000", "?"), line.replace("mem=ram", "mem=rom")]:
            with self.assertRaises(ValueError):
                ranges(invalid, "/work/Image", "/work/early.cpio.gz")
