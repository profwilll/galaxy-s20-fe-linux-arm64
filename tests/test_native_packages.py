import base64
import hashlib
from pathlib import Path
import tempfile
import unittest

from tools import native_packages as packages


class NativePackages(unittest.TestCase):
    def setUp(self):
        self.data = b"synthetic archive"
        checksum = base64.b64encode(hashlib.sha512(self.data).digest()).decode()
        self.row = dict(name="@test/linux-arm64", version="1.2.3", integrity="sha512-" + checksum,
                        license="MIT")

    def test_scoped_and_unscoped(self):
        name, url, _ = packages.archive(self.row)
        self.assertEqual(name, "linux-arm64-1.2.3.tgz")
        self.assertEqual(url, "https://registry.npmjs.org/@test/linux-arm64/-/" + name)
        _, bare, _ = packages.archive(dict(self.row, name="example"))
        self.assertEqual(bare, "https://registry.npmjs.org/example/-/example-1.2.3.tgz")
        self.assertEqual(len(packages.manifest()), 15)

    def test_reject_routes_and_floating_versions(self):
        for invalid in (dict(name="/tmp/file"), dict(name="../test"), dict(name="@test/../p"),
                        dict(name="https://example.org"), dict(name="bad?token"), dict(name="-flag"),
                        dict(version="latest"), dict(version="1.2.3#tag"), dict(integrity="sha512-1"),
                        dict(resolved="https://example.com"), dict(license="")):
            with self.subTest(fields=invalid), self.assertRaises(ValueError):
                packages.archive({**self.row, **invalid})

    def test_wheels(self):
        lines = packages.WHEELS.read_text().splitlines()
        self.assertEqual(len(packages.wheels(lines)), 27)
        name, url, digest = packages.wheels(lines[:2])[0]
        self.assertTrue(url.endswith(name))
        self.assertEqual(len(digest), 32)
        for bad in [lines[:1], lines * 2, [], [lines[0].replace("pythonhosted.org", "invalid"), lines[1]],
                    [lines[0].replace(".whl", ".zip"), lines[1]], [lines[0], "extra==" + lines[1]],
                    [lines[0], lines[1] + " --index-url=https://example.com"],
                    [lines[0], lines[1].replace("==", ">=")], [lines[0], lines[1][:-1]]]:
            with self.assertRaises(ValueError):
                packages.wheels(bad)

    def test_only_pinned_regular_files(self):
        with tempfile.TemporaryDirectory() as folder:
            name, _, digest = packages.archive(self.row)
            path = Path(folder) / name
            path.write_bytes(self.data)
            packages.verify(path, digest)
            packages.verify(path, hashlib.sha256(self.data).digest())
            with self.assertRaises(ValueError):
                packages.verify(path, b"short")
            alias = path.with_name("alias")
            alias.symlink_to(path)
            with self.assertRaises(ValueError):
                packages.verify(alias, digest)
            path.write_bytes(self.data[:-1])
            with self.assertRaises(ValueError):
                packages.verify(path, digest)


if __name__ == "__main__":
    unittest.main()
