"""The CVJ1 qcacld table is private, generated on the phone, and never replaced."""
import contextlib
import io
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import phone_wlan_id as wlan


class HandsetWlanIdTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.table = self.directory / "wlan_mac.bin"

    def test_one_private_local_unicast_address(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            wlan.provision(self.directory)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(stat.S_IMODE(self.table.stat().st_mode), 0o600)
        self.assertEqual(list(self.directory.iterdir()), [self.table])
        data = self.table.read_bytes()
        self.assertRegex(data, rb"\AIntf0MacAddress=[0-9A-F]{12}\nEND\n\Z")
        self.assertEqual(int(data.split(b"=")[1][:2], 16) & 3, 2)
        with self.assertRaises(FileExistsError):
            wlan.provision(self.directory)
        self.assertEqual(self.table.read_bytes(), data)
        self.assertEqual(list(self.directory.iterdir()), [self.table])

    def test_links_and_shared_directory_are_refused(self):
        victim = self.directory / "absent"
        self.table.symlink_to(victim)
        with self.assertRaises(FileExistsError):
            wlan.provision(self.directory)
        self.assertFalse(victim.exists())
        self.table.unlink()
        link = self.directory / "link"
        link.symlink_to(self.directory)
        with self.assertRaises(OSError):
            wlan.provision(link)
        self.directory.chmod(0o755)
        with self.assertRaises(PermissionError):
            wlan.provision(self.directory)
        self.assertFalse(self.table.exists())

    def test_no_partial_file_after_failed_sync(self):
        with mock.patch.object(wlan.os, "fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                wlan.provision(self.directory)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_wrong_target_cannot_provision(self):
        with mock.patch.object(wlan, "provision") as write:
            with mock.patch.object(wlan.os, "geteuid", return_value=1000):
                self.assertRaises(SystemExit, wlan.main)
            with mock.patch.object(wlan.os, "geteuid", return_value=0), \
                    mock.patch.object(wlan.os, "uname", return_value=mock.Mock(release="4.19-other")):
                self.assertRaises(SystemExit, wlan.main)
            write.assert_not_called()
