"""Reference DT ranges, never a real memory device."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import memory_map as mm


class Ranges(unittest.TestCase):
    def test_disjoint_union_and_partial_cover(self):
        first = [(20, 25), (1, 9), (25, 35), (3, 9), (15, 24)]
        second = [(0, 2), (6, 10), (12, 16), (24, 28), (34, 40)]
        self.assertEqual(mm.difference(first, second), [(2, 6), (16, 24), (28, 34)])
        self.assertEqual(mm.difference(first, []), [(1, 9), (15, 35)])
        self.assertEqual(mm.difference(first, first), [])

    def test_union_subtraction_against_small_address_space(self):
        import random
        rng = random.Random(8250)

        def model():
            intervals = [sorted(rng.sample(range(65), 2)) for _ in range(rng.randrange(12))]
            return intervals, {byte for a, b in intervals for byte in range(a, b)}

        for _ in range(200):
            first, a = model()
            second, b = model()
            spans = mm.difference(first, second)
            self.assertEqual([byte for lo, hi in spans for byte in range(lo, hi)], sorted(a - b))

    def test_bad_physical_extent(self):
        for start, length in [(0, 0), (-1, 5), (2**64 - 1, 2)]:
            with self.assertRaises(ValueError):
                mm.extent(start, length)

    def test_ranges_above_4g_and_ambiguous_flags(self):
        self.assertEqual(mm.pairs("1 0 0 ad00000 0 10000 0 200"),
                         [(1 << 32, (1 << 32) + 0xad00000), (0x10000, 0x10200)])
        for cells in ("0 0 1", "0 0 0 0", "0 0 0 100000000", "0 1 -1 0"):
            with self.assertRaises(ValueError):
                mm.pairs(cells)
        with self.assertRaises(ValueError):
            mm.region("ambiguous", "0 200 0 20", None, "", "")

    def test_differences_are_not_added_twice(self):
        upstream = {"fixed": [mm.region("a", "0 10 0 10", None, "", None)]}
        vendor = {"fixed": [mm.region("b", "0 5 0 1b", None, None, None, ""),
                            mm.region("c", "0 15 0 12", None, "", None)]}
        delta = mm.compare(upstream, vendor)
        self.assertEqual(delta["downstream_only"]["bytes"], 18)
        self.assertEqual(delta["mainline_only"]["bytes"], 0)
        self.assertEqual(delta["downstream_no_map_only"]["bytes"], 7)
        self.assertEqual(delta["downstream_only_if_no_ship_omitted"]["bytes"], 7)


@unittest.skipUnless(shutil.which("dtc") and shutil.which("fdtget"), "use the builder for real DTBs")
class OnDisk(unittest.TestCase):
    def test_static_dynamic_status_and_reservation_block(self):
        source = b"""/dts-v1/;
        /memreserve/ 0x1000 0x200;
        / { #address-cells = <2>; #size-cells = <2>;
            reserved-memory { #address-cells = <2>; #size-cells = <2>; ranges;
                first@2000 { reg = <0 0x2000 0 0x100>; no-map; };
                off@3000 { status = "disabled"; reg = <0 0x3000 0 0x200>; };
                pool { size = <0 0x4000>; reusable; };
            };
        };"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.dtb"
            subprocess.run(["dtc", "-o", path, "-O", "dtb", "-"], input=source, check=True)
            data = mm.read(path)
            self.assertEqual(len(data["fixed"]), 2)
            self.assertEqual(data["fixed"][0]["ranges"], [(0x1000, 0x1200)])
            self.assertEqual(data["dynamic"][0]["size"], 0x4000)
            self.assertEqual(data["skipped"], ["off@3000"])
            self.assertEqual(mm.compare(data, {"fixed": []})["mainline_only"]["bytes"], 0x300)
            path.write_bytes(path.read_bytes()[:-7])
            with self.assertRaises(ValueError):
                mm.read(path)


if __name__ == "__main__":
    unittest.main()
