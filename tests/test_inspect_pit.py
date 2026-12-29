"""A synthetic CSC and private-looking probe must never be treated as write authority."""
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import inspect_pit as pit

SIZES = {"boot": 65536, "recovery": 80756, "dtbo": 10240, "metadata": 32768,
         "cache": 614400, "super": 10051584, "userdata": 237370348,
         "vbmeta": 64, "vbmeta_samsung": 64, "xbl": 4096, "abl": 4096, "modem": 199680}
REPORT = {"schema": 1, "target_candidate": True, "flash_authorized": False,
          "model_mismatches": [], "stock_config": {"PSTORE": "y"}, "logical": ["system"],
          "properties": {"ro.product.model": "SM-G780G", "ro.boot.flash.locked": "1",
                         "ro.boot.verifiedbootstate": "green", "ro.bootloader": "G780GXXS3CVJ1",
                         "ro.product.name": "r8qxx", "ro.soc.model": "SM8250",
                         "ro.product.device": "r8q"},
          "partitions": {key: {"kib": size, "block": f"sda{i}"}
                         for i, (key, size) in enumerate(SIZES.items(), 1)}}


def fixture(sizes, *, device=8):
    # Generate arbitrary identifiers and offsets. No actual partition placement is encoded.
    data = bytearray(struct.pack("<II20s", 0x12349876, len(sizes), b"private"))
    for pos, (name, size) in enumerate(sizes.items()):
        data += struct.pack("<9I32s32s32s", 0, device, pos, 0, 0, 0, size // 4, 0, 0,
                            name.encode(), b"private-image", b"")
    return bytes(data)


def csc(path, data, second=False):
    memory = io.BytesIO()
    with tarfile.open(fileobj=memory, mode="w") as archive:
        for name in (["other.pit", "private.pit"] if second else ["private.pit"]):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    raw = memory.getvalue()
    raw += hashlib.md5(raw, usedforsecurity=False).hexdigest().encode() + b"  fixture.tar\n"
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


class CheckPIT(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.probe = self.root / "private-report.json"
        self.probe.write_text(json.dumps(REPORT))
        self.archive = self.root / "CSC_OMC_PRIVATE_G780G_fixture.tar.md5"
        self.data = fixture({key.upper(): size for key, size in SIZES.items()})

    def compare(self, sha, download=None):
        files = {self.archive, self.probe}
        args = []
        if download is not None:
            path = self.root / "private.pit"
            path.write_bytes(download)
            files.add(path)
            args = ["--download-pit", path]
        result = subprocess.run([sys.executable, pit.__file__, self.probe, self.archive,
                                 "--sha256", sha, *args], capture_output=True, text=True, timeout=12)
        self.assertNotIn("private", (result.stderr + result.stdout).lower())
        self.assertNotIn(sha, result.stdout + result.stderr)
        self.assertEqual(set(self.root.iterdir()), files)
        return result

    def test_only_selected_sizes_and_no_clearance(self):
        for data in (self.data, self.data.ljust(4096, b"\0")):
            sha = csc(self.archive, data)
            result = self.compare(sha)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(), sha)
            report = json.loads(result.stdout)
            self.assertEqual(report["matched_count"], 12)
            self.assertEqual(report["differences"], {})
            self.assertFalse(report["layout_verified"])
            self.assertFalse(report["flash_authorized"])
            self.assertEqual(report["disposition"], "stop")

    def test_opaque_trailer_and_unrelated_anomalies_are_reported_as_stop(self):
        for extra in (256, 512):
            table = fixture({**SIZES, "EXTRA": 32, "extra": 64})
            original = table.replace(b"EXTRA\0\0", b"EXTRA\0z") + b"x" * extra
            result = self.compare(csc(self.archive, original))
            self.assertEqual(result.returncode, 2)
            data = json.loads(result.stdout)
            self.assertFalse(data["differences"])
            self.assertEqual(data["matched_count"], 12)
            self.assertEqual(data["warnings"]["opaque_trailer_bytes"], extra)
            self.assertEqual(data["warnings"]["duplicate_unselected"], 1)
            self.assertEqual(data["warnings"]["nonzero_name_padding"], 1)
            self.assertEqual(data["disposition"], "stop")

    def test_two_xbl_copies_are_unresolved_without_hiding_other_results(self):
        sample = bytearray(fixture({**SIZES, "XBL": SIZES["xbl"]}))
        indices = [list(SIZES).index("xbl"), len(SIZES)]
        for unit, index in enumerate(indices, 1):
            struct.pack_into("<I", sample, 28 + 132 * index + 7 * 4, unit)
        result = self.compare(csc(self.archive, sample + bytes(512)))
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["differences"], {"xbl": "ambiguous_partition"})
        self.assertEqual(report["warnings"]["repeated_xbl"], 2)
        self.assertEqual(report["matched_count"], 11)
        self.assertFalse(report["flash_authorized"])
        for field, value in ((1, 4), (2, indices[0]), (5, 1), (6, 0), (7, 1)):
            changed = sample.copy()
            struct.pack_into("<I", changed, 28 + 132 * indices[1] + field * 4, value)
            with self.assertRaises(ValueError):
                pit.parse(changed)

    def test_download_checks_entire_table_and_records_suffix_separately(self):
        reference = self.data + b"x" * 512
        capture = (self.data + b"y" * 512).ljust(16384, b"\0")
        result = self.compare(csc(self.archive, reference), capture)
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["flash_authorized"])
        self.assertEqual(report["download"], {"header_equal": True, "all_entry_bytes_equal": True,
                         "entry_count": len(SIZES), "opaque_suffix_equal": False,
                         "zero_padding_bytes": 16384 - len(reference)})
        for pos in (9, 28 + 20, 28 + 32, len(self.data) - 1):
            altered = bytearray(capture)
            altered[pos] ^= 1
            result = pit.compare_download(reference, altered)
            self.assertEqual(result["header_equal"], pos >= 28)
            self.assertEqual(result["all_entry_bytes_equal"], pos < 28)
        for bad in (capture[:-1], capture + b"\0", capture[:-1] + b"x", bytes(16384)):
            with self.assertRaises(ValueError):
                pit.compare_download(reference, bad)

    def test_unknown_sector_missing_partition_and_mismatch(self):
        sizes = {**SIZES, "boot": 65540, "userdata": 0}
        del sizes["vbmeta"]
        result = self.compare(csc(self.archive, fixture(sizes)))
        self.assertEqual(result.returncode, 2)
        errors = json.loads(result.stdout)["differences"]
        self.assertEqual(errors, {"boot": "capacity_mismatch", "userdata": "unknown_extent",
                                  "vbmeta": "absent_from_pit"})
        result = self.compare(csc(self.archive, fixture(SIZES, device=2)))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["differences"]["boot"], "unverified_storage_type")

    def test_reject_ambiguous_headers_and_archives(self):
        for data in (self.data[:-1], b"BAD!" + self.data[4:], self.data + b"overflow",
                     self.data.ljust(4095, b"\0") + b"x", self.data[:4] + bytes([255]) * 4 + self.data[8:],
                     fixture({**SIZES, "BOOT": 4096}), fixture({**SIZES, "../bad": 4096})):
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                pit.parse(data)
        for sha in (csc(self.archive, self.data, second=True), "f" * 64):
            result = self.compare(sha)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)

    def test_ignore_candidate_bit_if_other_evidence_conflicts(self):
        sha = csc(self.archive, self.data)
        for attr, value in (("ro.product.name", "r8qxxx"), ("ro.bootloader", "G781BXXU1AABB"),
                            ("ro.boot.verifiedbootstate", "orange")):
            report = copy.deepcopy(REPORT)
            report["properties"][attr] = value
            self.probe.write_text(json.dumps(report))
            self.assertEqual(self.compare(sha).returncode, 2)
