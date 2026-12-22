"""UFS discovery must account for unit order and the 512-byte Linux sector convention."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

# The units have the same capacity. Linux saw them in reverse order.
UNITS = """R8Q_UFS_BEGIN 1
R8Q_UFS_UNIT 2 4096 16384
R8Q_UFS_UNIT 0 4096 16384
R8Q_UFS_PART 0 2 8240 8104
R8Q_UFS_PART 0 1 48 8192
R8Q_UFS_END
"""
PARTS = {"sdb": {"block": "sdb", "kib": 8192}, "sdc": {"block": "sdc", "kib": 8192},
         "xbl": {"block": "sdb1", "kib": 4096}, "xbl_config": {"block": "sdb2", "kib": 4052}}


class GeometryTest(unittest.TestCase):
    def test_unit_order_and_count_of_complete_assignments(self):
        from ufs import compare, parse
        result = compare(PARTS, parse(UNITS))
        self.assertEqual(result["capacity_assignments"], 1)
        self.assertFalse(result["layout_verified"])
        self.assertFalse(result["flash_authorized"])
        self.assertEqual(result["selected_partitions"], 2)
        # Unobserved partition labels cannot rule out the other assignment.
        smaller = {k: PARTS[k] for k in ("sdb", "sdc")}
        self.assertEqual(compare(smaller, parse(UNITS))["capacity_assignments"], 2)
        # No match when both whole disks require the same sole partition.
        both = PARTS | {"other": {"block": "sdc1", "kib": 4096}}
        self.assertEqual(compare(both, parse(UNITS))["capacity_assignments"], 0)
        change = dict(PARTS, xbl={"block": "sdb1", "kib": 4092})
        self.assertEqual(compare(change, parse(UNITS))["capacity_assignments"], 0)
        self.assertEqual(compare(PARTS, parse(UNITS.replace("R8Q_UFS_UNIT 2 4096 16384\n", "")))
                         ["capacity_assignments"], 0)

    def test_cli_only_emits_a_numeric_comparison_for_a_matching_stock_probe(self):
        import inspect_pit
        report = {"schema": 1, "target_candidate": True, "flash_authorized": False,
                  "model_mismatches": [], "stock_config": {"PSTORE": "y"}, "logical": ["system"],
                  "properties": {"ro.product.model": "SM-G780G", "ro.boot.flash.locked": "1",
                                 "ro.boot.verifiedbootstate": "green", "ro.bootloader": "G780GXXS3CVJ1",
                                 "ro.product.name": "r8qxx", "ro.soc.model": "SM8250",
                                 "ro.product.device": "r8q"}}
        lines = ["R8Q_UFS_BEGIN 1"]
        parts = {}
        for i, name in enumerate(("sdc", "sda", "sdd", "sdb")):
            parts[name] = {"block": name, "kib": 8192 + 4 * i}
            lines.append(f"R8Q_UFS_UNIT {i} 4096 {16384 + 8*i}")
            for j, label in enumerate(inspect_pit.SELECTED[i::4], 1):
                parts[label] = {"block": name + str(j), "kib": 64}
                lines.append(f"R8Q_UFS_PART {i} {j} {256*j} 128")
        report["partitions"] = parts
        text = "\n".join(lines + ["R8Q_UFS_END"])
        with tempfile.TemporaryDirectory() as tmp:
            probe, capture = Path(tmp) / "probe", Path(tmp) / "capture"

            def run(data, content=text):
                probe.write_text(json.dumps(data))
                capture.write_text(content)
                return subprocess.run([sys.executable, ROOT / "tools/ufs.py", probe, capture],
                                      text=True, capture_output=True, timeout=5)

            ok = run(report)
            self.assertEqual(ok.returncode, 0)
            self.assertEqual(json.loads(ok.stdout),
                             {"stock_units": 4, "observed_units": 4, "selected_partitions": 12,
                              "capacity_assignments": 1, "layout_verified": False, "flash_authorized": False})
            mismatch = run(report, text.replace(" 128", " 120", 1))
            self.assertEqual(mismatch.returncode, 2)
            self.assertEqual(json.loads(mismatch.stdout)["capacity_assignments"], 0)
            wrong = dict(report["properties"], **{"ro.product.name": "r8qxxx"})
            for result in (run(dict(report, properties=wrong)), run(report, text + "\nprivate"),
                           run(dict(report, flash_authorized=True)),
                           run(dict(report, partitions={"private": {}}))):
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("private", result.stderr)

    def test_reject_damaged_geometry(self):
        from ufs import parse
        for wrong in (UNITS * 2, UNITS[18:], UNITS[:-9], UNITS.replace(" 2 4096", " 0 4096"),
                      UNITS.replace("PART 0 1", "PART 1 1"), UNITS.replace("PART 0 1", "PART 0 2"),
                      UNITS.replace("4096", "1234"), UNITS.replace(" 48 ", " 49 "),
                      UNITS.replace(" 48 ", " 56 "), UNITS.replace("8104", "8200"),
                      UNITS.replace("8192", "0"), UNITS.replace("PART 0 2", "PART 0 0"),
                      UNITS.replace(" 48 ", " -8 "), UNITS.replace(" 48 ", " hidden ")):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                parse(wrong)

    def test_reject_partial_or_duplicate_stock_entries(self):
        from ufs import compare, parse
        for entry in ({"block": "sdb2", "kib": 4052}, {"block": "sdb5", "kib": True},
                      {"block": "sdd7", "kib": 64}, {"block": "sdb1", "kib": None},
                      {"block": "sdb0", "kib": 42}, {"block": "vda2", "kib": 4052}):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                compare(PARTS | {"other": entry}, parse(UNITS))

    def test_read_numeric_geometry_only_from_the_ufs_host(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            controller = root / "devices/virtual-platform"
            unit = controller / "host1/target1:0:0/1:0:0:2"
            disk = unit / "block/sdf"
            (disk / "queue").mkdir(parents=True)
            (disk / "device").symlink_to(unit)
            (disk / "size").write_text("16384\n")
            (disk / "queue/logical_block_size").write_text("4096\n")
            (unit / "serial").write_text("sensitive serial\n")
            part = disk / "sdf1"
            part.mkdir()
            for key, value in [("partition", 1), ("start", 48), ("size", 8192)]:
                (part / key).write_text(str(value) + "\n")
            (root / "block").mkdir()
            (root / "block/sdf").symlink_to(disk)

            def run():
                return subprocess.run([ROOT / "src/ufs", root], text=True, capture_output=True, timeout=5)

            self.assertNotEqual(run().returncode, 0)
            for name in ("sd", "ufshcd", "ufshcd-qcom"):
                driver = root / "drivers" / name
                driver.mkdir(parents=True)
                (controller / "driver").symlink_to(driver)
                result = run()
                if name == "sd":
                    self.assertNotEqual(result.returncode, 0)
                else:
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "R8Q_UFS_BEGIN 1\nR8Q_UFS_UNIT 2 4096 16384\n"
                                     "R8Q_UFS_PART 2 1 48 8192\nR8Q_UFS_END\n")
                (controller / "driver").unlink()
            (controller / "driver").symlink_to(driver)
            (part / "size").write_text("private\n")
            bad = run()
            self.assertNotEqual(bad.returncode, 0)
            self.assertNotIn("R8Q_UFS_END", bad.stdout)
            self.assertNotIn("private", bad.stdout + bad.stderr)


class VirtualUFSTest(unittest.TestCase):
    def test_primary_and_backup_use_4k_lba_with_identical_entries(self):
        import struct
        import zlib
        sys.path.insert(0, str(ROOT / "lab"))
        import ufs_lab as lab
        for lun, (blocks, entries) in lab.LAYOUT.items():
            body = lab.blank(lun)
            self.assertEqual(len(body), blocks * 4096)
            self.assertEqual(body[510:512], b"\x55\xaa")
            self.assertEqual(body[450], 0xee)
            self.assertEqual(body[8192:24576], body[-20480:-4096])
            for index, other, table in ((1, blocks - 1, 2), (blocks - 1, 1, blocks - 5)):
                header = bytearray(body[index * 4096:index * 4096 + 92])
                self.assertEqual(header[:8], b"EFI PART")
                self.assertEqual(struct.unpack_from("<QQQQ", header, 24), (index, other, 6, blocks - 6))
                self.assertEqual(struct.unpack_from("<QII", header, 72), (table, 128, 128))
                self.assertEqual(struct.unpack_from("<I", header, 88)[0], zlib.crc32(body[8192:24576]))
                saved, = struct.unpack_from("<I", header, 16)
                header[16:20] = bytes(4)
                self.assertEqual(saved, zlib.crc32(header))
            for n, (start, length) in entries.items():
                offset = 8192 + (n - 1) * 128
                self.assertEqual(struct.unpack_from("<QQ", body, offset + 32), (start, start + length - 1))
            del body

    def test_virtual_run_checks_every_extent_and_the_guest_end_marker(self):
        sys.path.insert(0, str(ROOT / "lab"))
        import ufs_lab as lab
        text = """Private console noise
R8Q_UFS_BEGIN 1
R8Q_UFS_UNIT 3 4096 32768
R8Q_UFS_PART 3 23 4096 8192
R8Q_UFS_PART 3 24 16384 8192
R8Q_UFS_UNIT 0 4096 24576
R8Q_UFS_PART 0 8 2048 8192
R8Q_UFS_PART 0 25 16384 128
R8Q_UFS_UNIT 2 4096 16384
R8Q_UFS_PART 2 2 8240 8104
R8Q_UFS_PART 2 1 48 8192
R8Q_UFS_UNIT 1 4096 16384
R8Q_UFS_PART 1 1 48 6144
R8Q_UFS_END
R8Q_UFS_DONE
"""
        self.assertNotIn("Private", lab.verify(text))
        for bad in (text.replace("R8Q_UFS_DONE", ""), text.replace(" 48 6144", " 56 6144"),
                    text.replace(" 25 ", " 26 "), text.replace("4096", "512", 1),
                    text + "Kernel panic", text + text):
            with self.assertRaises((ValueError, RuntimeError)):
                lab.verify(bad)

    def test_only_in_memory_synthetic_lus_and_no_mounts(self):
        sys.path.insert(0, str(ROOT / "lab"))
        import ufs_lab as lab
        with tempfile.TemporaryDirectory(prefix="r8q-ufs-", dir="/tmp") as directory:
            args = lab.attach(Path(directory))
            drives = [args[i+1] for i, arg in enumerate(args) if arg == "-drive"]
            self.assertEqual(len(drives), 4)
            self.assertTrue(all("readonly=on" in d and "format=raw" in d and
                                d.startswith("file=" + directory + "/") for d in drives))
            with self.assertRaises((ValueError, FileExistsError)):
                lab.attach(Path(directory))
        with self.assertRaises(ValueError):
            lab.attach(ROOT)
