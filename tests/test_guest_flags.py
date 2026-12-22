"""Exercise the actual guest kernel argument checks without running a guest init."""
from pathlib import Path
import re
import subprocess
import unittest

LAB = Path(__file__).resolve().parents[1] / "lab"


class GuestAuthorizationTest(unittest.TestCase):
    def test_explicit_flag_cannot_match_an_init_path_or_assignment(self):
        scripts = {"bootstrap": "bootstrap", "seed": "seed", "pstore-init": "pstore_test",
                   "timer-init": "timer_reset",
                   "guest/install": "seed", "guest/end": "lab",
                   "guest/wifi-setup": "wifi_test", "guest/wifi-test": "wifi_test"}
        for script, name in scripts.items():
            with self.subTest(script=script):
                text = (LAB / script).read_text()
                clause = re.search(r"grep -Eq '([^']+)' /proc/cmdline", text)
                self.assertIsNotNone(clause)
                flag = "r8q." + name
                for line in (flag, "init=/r8q/seed " + flag + " rw", "rw " + flag,
                             "init=/r8q/" + name, flag + ".test", "other=" + flag, flag + "=0"):
                    result = subprocess.run(["grep", "-Eq", clause[1]], input=line + "\n", text=True)
                    self.assertEqual(result.returncode == 0, flag in line.split())
