"""Synthetic archives only. No firmware or device access."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/inspect_stock.py"
ENTRIES = {
    "AP": ["boot.img.lz4", "dtbo.img", "recovery.img", "super.img", "vbmeta.img"],
    "BL": ["abl.elf", "xbl.elf.lz4", "vbmeta_samsung.img"],
    "CP": ["modem.bin"],
    "CSC": ["cache.img"],
}


class StockTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.kit = {role: self.package(role, entries) for role, entries in ENTRIES.items()}

    def package(self, role, entries, *, link=False, truncate=False):
        path = self.base / f"{role}_G780GXXS3CVJ1_test.tar.md5"
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            for name in entries:
                header = tarfile.TarInfo(name)
                if link:
                    header.type = tarfile.SYMTYPE
                    header.linkname = "/tmp/never"
                else:
                    header.size = 4
                archive.addfile(header, io.BytesIO(b"mock"))
        data = buffer.getvalue()
        if truncate:
            data = data[:600]
        checksum = hashlib.md5(data, usedforsecurity=False).hexdigest().encode("ascii")
        path.write_bytes(data + checksum + b"  test.tar\n")
        return path

    def report(self, code=2):
        before = {f.name: f.read_bytes() for f in self.base.iterdir()}
        ret = subprocess.run([sys.executable, TOOL, *self.kit.values()], cwd=self.base,
                             capture_output=True, text=True, timeout=5)
        self.assertEqual(ret.returncode, code, ret.stderr)
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.base.iterdir()})
        answer = json.loads(ret.stdout)
        self.assertFalse(answer["flash_authorized"])
        self.assertFalse(answer["restore_validated"])
        self.assertNotIn(str(self.base), ret.stdout)
        return answer

    def test_four_roles_and_headers_still_require_manual_review(self):
        result = self.report(0)
        self.assertEqual(result["disposition"], "manual_review")
        sha = hashlib.sha256(self.kit["AP"].read_bytes()).hexdigest()
        self.assertEqual(result["packages"]["AP"]["sha256"], sha)

    def test_compressed_embedded_pit_and_protected_partitions(self):
        self.package("CSC", ["cache.img", "meta-data/r8q.PIT.LZ4", "efs.img", "modemst2.bin.lz4"])
        reasons = self.report()["blocks"]
        self.assertIn("embedded_pit", reasons)
        self.assertIn("protected_partition", reasons)

    def test_partial_model_and_build_mismatches(self):
        del self.kit["CP"]
        self.package("AP", ["recovery.img"])
        path = self.kit["BL"]
        self.kit["BL"] = path.rename(self.base / "BL_G781BXXU3ABCD_test.tar.md5")
        reasons = self.report()["blocks"]
        self.assertIn("model_not_confirmed", reasons)
        self.assertIn("missing_CP", reasons)
        self.assertIn("missing_boot.img", reasons)

    def test_matching_model_with_mixed_ap_bl_versions(self):
        self.kit["BL"] = self.kit["BL"].rename(self.base / "BL_G780GXXS4ABCD_test.tar.md5")
        self.assertIn("ap_bl_mismatch", self.report()["blocks"])

    def test_footer_mismatch_and_truncation_are_not_ignored(self):
        raw = bytearray(self.kit["BL"].read_bytes())
        raw[513] ^= 1
        self.kit["BL"].write_bytes(raw)
        self.package("CP", ["modem.bin"], truncate=True)
        errors = self.report()["blocks"]
        self.assertIn("BL_checksum", errors)
        self.assertIn("CP_invalid_archive", errors)

    def test_link_path_escape_manifest_and_duplicate_role(self):
        self.package("BL", ["xbl.elf"], link=True)
        self.package("CSC", ["../../cache.img"])
        self.package("CP", ["modem.bin", "meta-data/download-list.txt"])
        self.kit["again"] = self.kit["AP"]
        reasons = self.report()["blocks"]
        self.assertIn("BL_invalid_archive", reasons)
        self.assertIn("CSC_invalid_archive", reasons)
        self.assertIn("duplicate_AP", reasons)
        self.assertIn("download_list_needs_review", reasons)

    def test_home_csc_is_not_a_substitute(self):
        self.kit["CSC"] = self.kit["CSC"].rename(self.base / "HOME_CSC_G780GXXS3CVJ1.tar.md5")
        self.assertIn("missing_CSC", self.report()["blocks"])

    def test_owo_rbs_metadata_is_covered_by_md5_but_outside_the_tar(self):
        path = self.kit["CSC"]
        tar = path.read_bytes().rsplit(b"  test.tar", 1)[0][:-32]
        record = (b"Show the build information\nRBS BUILD_ID:56231776\n"
                  + f"original_tar_file_size:{len(tar)}\n".encode())
        name = b"  CSC_OWO_G780GOWO3CVI1_CL24797823_QB56231776_REV00_user_low_ship_MULTI_CERT.tar\n"

        def write(prefix, filename=name, hashed=None):
            covered = prefix if hashed is None else hashed
            checksum = hashlib.md5(tar + covered, usedforsecurity=False).hexdigest().encode()
            path.write_bytes(tar + prefix + checksum + filename)

        write(record)
        self.assertTrue(self.report(0)["packages"]["CSC"]["md5_matches"])
        write(record, hashed=b"")
        self.assertIn("CSC_checksum", self.report()["blocks"])
        for prefix, label in ((record + record, name), (record + b"unknown\n", name),
                              (record.replace(str(len(tar)).encode(), b"512"), name),
                              (record, name.replace(b"QB56231776", b"QB56231777")),
                              (record, name.replace(b"G780G", b"G781B"))):
            write(prefix, label)
            self.assertIn("CSC_invalid_archive", self.report()["blocks"])

    def test_opaque_trailing_records_and_duplicate_normalized_entries_fail(self):
        self.package("CP", ["modem.bin", "extra/MODEM.bin.LZ4"])
        archive = self.kit["AP"]
        first, _ = archive.read_bytes().rsplit(b"  test.tar", 1)
        data = first[:-32] + first[:-32]
        archive.write_bytes(data + hashlib.md5(data, usedforsecurity=False).hexdigest().encode() + b"\n")
        reasons = self.report()["blocks"]
        self.assertIn("AP_invalid_archive", reasons)
        self.assertIn("CP_invalid_archive", reasons)
