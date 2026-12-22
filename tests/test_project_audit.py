"""Static migration inventory, without invoking the software being inventoried."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from tools import project_audit as audit


class ProjectAudit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "private-example"
        (self.repo / ".git").mkdir(parents=True)

    def write(self, name, value):
        (self.repo / name).write_text(json.dumps(value))

    def read(self):
        report = audit.inventory(self.root)
        self.assertNotIn("private-example", json.dumps(report))
        self.assertEqual(len(report["projects"]), 1)
        return report["projects"][0]

    def test_lock_metadata(self):
        self.write("package.json", {"name": "private-example", "scripts": {"preinstall": "exit 1"}})
        self.write("package-lock.json", {"lockfileVersion": 3, "packages": {
            "": {"hasInstallScript": True},
            "node_modules/a": {"cpu": ["x64"], "optional": True},
            "node_modules/b": {"cpu": ["arm64"], "os": ["linux"], "libc": "glibc",
                               "resolved": "file:private-example", "hasInstallScript": True},
            "node_modules/c": {"cpu": ["!arm64", "x64"], "devOptional": True},
            "node_modules/d": {"libc": ["musl"]},
            "node_modules/e": {"os": ["!darwin"], "link": True}
        }})
        row = self.read()["npm"]
        self.assertTrue(row["root_install_script"])
        self.assertEqual(row["entries"], 5)
        self.assertEqual(row["excluded_optional"], 1)
        self.assertEqual(row["excluded_other"], 2)
        self.assertEqual(row["mentions_arm64"], 1)
        self.assertEqual(row["install_scripts"], 1)
        self.assertEqual(row["links"], 1)

    def test_constraints(self):
        for constraint, expected in [(None, True), ("any", True), (["!x64"], True),
                                     (["x64", "arm64"], True), (["arm64", "!arm64"], False),
                                     (["x64", "!arm"], False)]:
            with self.subTest(constraint=constraint):
                self.assertEqual(audit.match("arm64", constraint), expected)
        with self.assertRaises(ValueError):
            audit.match("arm64", [3])

    def test_root_conflict_even_when_missing_lock(self):
        self.write("package.json", {"cpu": "x64"})
        npm = self.read()["npm"]
        self.assertTrue(npm["root_excluded"])
        self.assertEqual(npm["lock"], "missing")

    def test_python(self):
        (self.repo / "pyproject.toml").write_text(
            '[project]\nname="private-example"\nrequires-python=">=3.14"\n'
            'dependencies=["x", "y @ file:private-example"]\n[build-system]\nrequires=["z"]')
        row = self.read()["python"]
        self.assertTrue(row["requires_python"])
        self.assertTrue(row["build_system"])
        self.assertEqual(row["dependencies"], 2)

    def test_missing_or_legacy_data_is_visible(self):
        self.write("package.json", {})
        for lock in ({"lockfileVersion": 1}, {"packages": {"": {}}, "lockfileVersion": 8},
                     {"lockfileVersion": 2, "packages": {"": {}, "a": {"os": [42]}}},
                     {"lockfileVersion": 3, "packages": {"": {}, "a": {"optional": "yes"}}}):
            self.write("package-lock.json", lock)
            self.assertEqual(self.read()["npm"]["lock"], "review")
        (self.repo / "pyproject.toml").write_text("[private-example")
        self.assertEqual(self.read()["python"], {"manifest": "review"})

    def test_local_labels_only_by_request(self):
        (self.repo / "requirements.txt").write_text("private-example")
        (self.repo / "package.json").write_text('{"cpu":"arm64","cpu":"x64"}')
        self.write("package-lock.json", {"lockfileVersion": 2, "packages": {"": {}}})
        row = self.read()
        self.assertEqual(row["npm"]["manifest"], "review")
        self.assertEqual(row["npm"]["lock"], "parsed")
        self.assertEqual(row["markers"], ["requirements.txt"])
        self.assertNotIn("name", row)
        named = audit.inventory(self.root, names=True)["projects"]
        self.assertEqual(named[0]["name"], self.repo.name)

    def test_symlinks_fifo_and_read_limit(self):
        (self.root / "other").symlink_to(self.repo)
        secret = self.root / "private-example.txt"
        secret.write_text('{"scripts":{"install":"private-example"}}')
        (self.repo / "package.json").symlink_to(secret)
        os.mkfifo(self.repo / "package-lock.json")
        with (self.repo / "pyproject.toml").open("wb") as f:
            f.truncate(audit.LIMIT + 1)
        row = self.read()
        self.assertEqual(row["npm"]["manifest"], "review")
        self.assertEqual(row["npm"]["lock"], "review")
        self.assertEqual(row["python"], {"manifest": "review"})
