"""Exercise private provisioning with synthetic input over a pipe."""
import hashlib
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools/provision_wifi.py"


class PrivateWifiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "wpa_supplicant-wlan0.conf"

    def invoke(self, data, ok=False, directory=None):
        result = subprocess.run([sys.executable, TOOL, directory or self.root, "--stdin"],
                                input=data, capture_output=True, timeout=5, umask=0)
        self.assertEqual(result.returncode, 0 if ok else 1)
        self.assertEqual(result.stdout, b"")
        if ok:
            self.assertEqual(result.stderr, b"")
        else:
            self.assertEqual(result.stderr, b"No new profile. Check private directory, "
                                            b"existing file and WPA2 inputs.\n")

    def test_wpa2_vector_mode_and_literal_metacharacters(self):
        self.invoke(b"IEEE\npassword\n", ok=True)
        text = self.dest.read_text()
        self.assertIn("ssid=49454545\n", text)
        self.assertIn("psk=f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e\n", text)
        self.assertNotIn("password", text)
        self.assertIn("update_config=0\n", text)
        self.assertEqual(stat.S_IMODE(self.dest.stat().st_mode), 0o600)
        self.dest.unlink()
        name, password = b'Lab "# {}', b"  private ! $  "
        self.invoke(name + b"\n" + password + b"\n", ok=True)
        data = self.dest.read_bytes()
        self.assertIn(hashlib.pbkdf2_hmac("sha1", password, name, 4096, 32).hex().encode(), data)
        self.assertNotIn(name, data)
        self.assertNotIn(password, data)

    def test_refuse_malformed_pipe_and_unsafe_destinations(self):
        for data in (b"", b"private\nshort\n", b"\npassword\n", b"a" * 33 + b"\npassword\n",
                     b"private\n" + b"z" * 64 + b"\n", b"private\npassword\nextra\n",
                     b"private\npassword", b"private\npassword\x00\n"):
            self.invoke(data)
            self.assertFalse(self.dest.exists())
        sample = b"private\n" + b"A0" * 32 + b"\n"
        shared = self.root / "public"
        shared.mkdir()
        shared.chmod(0o755)
        self.invoke(sample, directory=shared)
        link = self.root / "redirect"
        link.symlink_to(self.root)
        self.invoke(sample, directory=link)
        target = self.root / "other"
        self.dest.symlink_to(target)
        self.invoke(sample)
        self.assertFalse(target.exists())
        self.dest.unlink()
        self.invoke(sample, ok=True)
        before = self.dest.read_bytes()
        self.assertIn(b"a0" * 32, before)
        self.invoke(b"other\npassword\n")
        self.assertEqual(before, self.dest.read_bytes())
