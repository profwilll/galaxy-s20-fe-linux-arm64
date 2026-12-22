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
