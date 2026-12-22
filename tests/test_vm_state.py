from pathlib import Path
import subprocess
import sys
import unittest

COMMAND = Path(__file__).resolve().parents[1] / "lab/guest/check-state"


class SoakTest(unittest.TestCase):
    def test_an_unexpected_new_boot_is_not_progress(self):
        result = subprocess.run([sys.executable, COMMAND, "wrong-boot"],
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected reboot", result.stderr)

    def test_one_disabled_service_fails_the_guest(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            ctl = Path(directory) / "systemctl"
            ctl.write_text("""#!/bin/sh
printf 'Id=ssh.service\\nActiveState=active\\nUnitFileState=enabled\\n\\n'
printf 'Id=tailscaled.service\\nActiveState=active\\nUnitFileState=disabled\\n'
""")
            ctl.chmod(0o700)
            current = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
            result = subprocess.run([sys.executable, COMMAND, current],
                                    env=dict(os.environ, PATH=directory + ":" + os.environ["PATH"]),
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("tailscaled.service is not enabled", result.stderr)
