"""Local configuration and firmware must never be copied implicitly."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InstallConfigTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.stage = self.repo / "guest-etc"
        shutil.copytree(ROOT / "config", self.repo / "config")
        (self.repo / "tools").mkdir()
        self.tool = self.repo / "tools/install-config.py"
        shutil.copyfile(ROOT / "tools/install-config.py", self.tool)

    def populate(self):
        return subprocess.run([sys.executable, self.tool, self.stage], capture_output=True, timeout=5)

    def test_unlisted_wifi_credential_stays_out(self):
        forbidden = Path("systemd/network/private.psk")
        (self.repo / "config/etc" / forbidden).write_text("fake token")
        self.assertEqual(self.populate().returncode, 0)
        self.assertFalse((self.stage / forbidden).exists())
        self.assertTrue((self.stage / "ssh/sshd_config.d/00-r8q.conf").is_file())
        self.assertNotEqual(self.populate().returncode, 0)

    def test_an_allowed_path_cannot_link_to_a_secret(self):
        ssh = self.repo / "config/etc/ssh/sshd_config.d/00-r8q.conf"
        ssh.rename(self.repo / "private")
        ssh.symlink_to(self.repo / "private")
        self.assertNotEqual(self.populate().returncode, 0)
        self.assertFalse(self.stage.exists())
