import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HandsetCheckTest(unittest.TestCase):
    def test_other_model_cannot_reach_upload(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "adb"
            fake.write_text("""#!/bin/sh
case "$*" in
'devices -l') echo 'hidden device usb:1-2 transport_id:2' ;;
'-t 2 shell sh -s') cat >/dev/null; echo ro.product.model=SM-G781B ;;
'-t 2 exec-out cat /proc/config.gz') exit 1 ;;
*) echo unsafe; exit 42 ;;
esac
""")
            fake.chmod(0o700)
            ret = subprocess.run([sys.executable, str(ROOT / "tools/handset_test.py")],
                                 text=True, capture_output=True,
                                 env=dict(os.environ, PATH=folder + ":" + os.environ["PATH"]))
            self.assertEqual(ret.returncode, 2)
            self.assertIn("identity", ret.stderr)

    def test_corrupt_upload_is_reported_and_cleaned_without_execution(self):
        import shutil
        from test_phone import USB, VALID
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tools").mkdir()
            for script in ["phone.py", "handset_test.py", "device_temp.py"]:
                if (ROOT / "tools" / script).exists():
                    shutil.copy(ROOT / "tools" / script, root / "tools" / script)
            (root / ".local/work").mkdir(parents=True)
            (root / ".local/work/r8q-health").write_bytes(b"stand-in")
            builder = root / "tools/builder"
            builder.write_text("#!/bin/sh\nexit 0\n")
            builder.chmod(0o700)
            fake = root / "adb"
            fake.write_text("""#!/bin/sh
case "$*" in
'devices -l') echo "$USB" ;;
'-t 5 shell sh -s') cat >/dev/null; printf '%s' "$FACTS" ;;
'-t 5 exec-out cat /proc/config.gz') exit 1 ;;
'-t 5 shell mktemp -d '*) echo /data/local/tmp/r8q-health.1234abcd ;;
'-t 5 push '*) exit 0 ;;
'-t 5 shell sha256sum '*) echo 'incorrect  file' ;;
'-t 5 shell rm '*r8q-health.1234abcd*) echo done >"$CLEAN" ;;
*) exit 42 ;;
esac
""")
            fake.chmod(0o700)
            clean = root / "removed"
            ret = subprocess.run([sys.executable, root / "tools/handset_test.py"],
                                 text=True, capture_output=True, timeout=10,
                                 env=dict(os.environ, PATH=folder + ":" + os.environ["PATH"],
                                          CLEAN=str(clean), USB=USB, FACTS=VALID))
            self.assertEqual(ret.returncode, 1)
            self.assertIn("hash differs", ret.stderr)
            self.assertTrue(clean.is_file())
            self.assertIn("/data/local/tmp/r8q-health.1234abcd", ret.stderr)
