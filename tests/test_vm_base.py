"""Only an audited, identity-free Debian base can be used for provisioning."""
from pathlib import Path
import sys
import unittest

LAB = Path(__file__).resolve().parents[1] / "lab"
sys.path.insert(0, str(LAB))
import vm
sys.path.pop(0)


class BaseImageTest(unittest.TestCase):
    def setUp(self):
        self.lock = ("1" * 64 + "  base_9.3_all.deb\n" +
                     "2" * 64 + "  libtest_1%3a3.1+4_arm64.deb\n")
        self.packages = "base\t9.3\nlibtest:arm64\t1:3.1+4\n"

    def test_require_full_versioned_manifest(self):
        vm.check_packages(self.packages, self.lock)
        for report in ("", "base\t9.3\n", self.packages.replace("1:3", "3"),
                       self.packages.replace(":arm64", ":amd64"), self.packages * 2,
                       self.packages + "extra\t1.0\n"):
            with self.subTest(report=report), self.assertRaises(ValueError):
                vm.check_packages(report, self.lock)

    def test_reject_base_machine_identity(self):
        vm.check_identity("0", "sshd_config\nssh_config", "root:!:20000:0:99999:7:::")
        for size, keys, shadow in [("33", "", "root:!:0:"), ("0", "ssh_host_rsa_key", "root:*:0:"),
                                   ("0", "", "root::0:"), ("0", "", "operator:!:1:")]:
            with self.subTest(size=size), self.assertRaises(ValueError):
                vm.check_identity(size, "sshd_config\n" + keys, shadow)
