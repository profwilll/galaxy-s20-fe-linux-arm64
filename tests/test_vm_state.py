from pathlib import Path
import runpy
import subprocess
import sys
import unittest

COMMAND = Path(__file__).resolve().parents[1] / "lab/guest/check-state"


class SoakTest(unittest.TestCase):
    def test_timer_history_has_no_holes_or_backwards_samples(self):
        read = runpy.run_path(str(COMMAND))["timer_status"]

        def history(*points):
            return [{"uptime_s": uptime, "mem_available_kib": 450000, "arch": "aarch64"}
                    for uptime in points]

        self.assertEqual(read(history(60, 123, 184), 211), (27, 63))
        self.assertEqual(read(history(43), 58), (15, 0))
        for samples in ([], history(26, 145, 209), history(111, 111), history(245),
                        history(46), history(203, 192), history(60, True, 200)):
            with self.subTest(case=samples), self.assertRaises(SystemExit):
                read(samples, 211)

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
