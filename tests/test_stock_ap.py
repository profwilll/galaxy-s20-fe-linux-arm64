"""Generate a private AP substitute with exactly two interesting members."""
import ctypes as c
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import stock_ap

BUILD = "G780GXXS3CVJ1"


def frame(payload):
    """Use the upstream encoder with its default settings for test data only."""
    lib = c.CDLL("liblz4.so.1")
    lib.LZ4F_compressFrameBound.argtypes = (c.c_size_t, c.c_void_p)
    lib.LZ4F_compressFrameBound.restype = c.c_size_t
    lib.LZ4F_compressFrame.argtypes = (c.c_void_p, c.c_size_t, c.c_char_p, c.c_size_t, c.c_void_p)
    lib.LZ4F_compressFrame.restype = c.c_size_t
    out = c.create_string_buffer(lib.LZ4F_compressFrameBound(len(payload), None))
    size = lib.LZ4F_compressFrame(out, len(out), bytes(payload), len(payload), None)
    if size > len(out):
        raise ValueError("test encoder failed")
    return out.raw[:size]


def package(directory, entries, build=BUILD):
    path = directory / f"AP_{build}_fixture.tar.md5"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for name, data in entries.items():
            header = tarfile.TarInfo(name)
            header.size = len(data)
            archive.addfile(header, io.BytesIO(data))
    raw = buf.getvalue()
    body = raw + hashlib.md5(raw, usedforsecurity=False).hexdigest().encode() + b"  test.tar\n"
    path.write_bytes(body)
    return path, hashlib.sha256(body).hexdigest()


def images(kernel, table):
    return {"boot.img.lz4": frame(kernel), "dtbo.img.lz4": frame(table),
            "super.img.lz4": b"never decompress this", "vbmeta.img": b"unused",
            "recovery.img": b"unused"}


class StockAP(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.kernel = b"A\0" * 65537
        self.table = b"B" * 1024
        self.items = images(self.kernel, self.table)

    def test_one_frame_or_plain_payload_and_no_new_files(self):
        for plain in (False, True):
            if plain:
                self.items.pop("boot.img.lz4")
                self.items["boot.img"] = self.kernel
            path, sha = package(self.root, self.items)
            data = stock_ap.load(path, sha, BUILD, 129, 1)
            self.assertEqual(data, (self.kernel, self.table))
            self.assertEqual(list(self.root.iterdir()), [path])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha)

    def test_lz4_rejects_extra_and_truncated_data(self):
        blob = frame(self.table)
        self.assertEqual(stock_ap.decompress(blob, 1024), self.table)
        for data in (blob + blob, blob[:-1], blob + b"\0", blob[1:], b"", frame(b""),
                     b"\x50\x2a\x4d\x18" + bytes(4), frame(self.table + b"!")):
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                stock_ap.decompress(data, 1024)

    def test_fail_closed_on_size_hash_footer_build_and_symlink(self):
        path, sha = package(self.root, self.items)
        link = self.root / f"AP_{BUILD}_link.tar.md5"
        link.symlink_to(path)
        for args in ((path, sha, BUILD, 128, 1), (path, sha, BUILD, 129, 0),
                     (path, sha, BUILD, 131073, 1), (path, sha, BUILD, 129, 65537),
                     (path, sha, "G780GXXS3CVK1", 129, 1), (path, "a" * 64, BUILD, 129, 1),
                     (link, sha, BUILD, 129, 1)):
            with self.assertRaises(ValueError):
                stock_ap.load(*args)
        damaged = bytearray(path.read_bytes())
        damaged[600] ^= 1
        path.write_bytes(damaged)
        with self.assertRaises(ValueError):
            stock_ap.load(path, hashlib.sha256(damaged).hexdigest(), BUILD, 129, 1)

    def test_cli_wrong_digest_and_conflicting_model_fail_without_echoing_inputs(self):
        path, sha = package(self.root, self.items)
        cmd = [sys.executable, stock_ap.__file__, path, self.root / "private.dtb",
               "--build", BUILD, "--sha256", "f" * 64, "--dtb-index", "0",
               "--dtbo-index", "3", "--boot-kib", "129", "--dtbo-kib", "1"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        for private in ("private.dtb", "f" * 64, str(self.root), path.name):
            self.assertNotIn(private, result.stderr)
        other = path.rename(path.with_name(f"AP_{BUILD}_G781B_fixture.tar.md5"))
        with self.assertRaises(ValueError):
            stock_ap.load(other, sha, BUILD, 129, 1)

    def test_reject_ambiguous_or_missing_members_and_wrong_target(self):
        items = self.items.copy()
        items.pop("super.img.lz4")
        for bad in (items, {**self.items, "boot.img": b"x"},
                    {**self.items, "dir/BOOT.img": b"x"}):
            path, sha = package(self.root, bad)
            with self.assertRaises(ValueError):
                stock_ap.load(path, sha, BUILD, 129, 1)
        wrong = "G781BXXU3CVJ1"
        path, sha = package(self.root, self.items, wrong)
        with self.assertRaises(ValueError):
            stock_ap.load(path, sha, wrong, 129, 1)
