"""Permission, actual boot state and an unsupported handset must remain distinct."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools/unlock_state.py"
LOCKED = {
    "schema": 1, "target_candidate": True, "model_mismatches": [], "flash_authorized": False,
    "observations": {"arch": "aarch64", "wifi": "associated"},
    "logical": ["system", "vendor"], "stock_config": {"ARM64": "y"},
    "partitions": {k: {"block": f"sda{i}", "kib": 65536} for i, k in enumerate(
        ("boot", "recovery", "dtbo", "super", "userdata", "vbmeta", "vbmeta_samsung"), 1)},
    "properties": {
        "ro.product.model": "SM-G780G", "ro.product.vendor.model": "SM-G780G",
        "ro.boot.em.model": "SM-G780G", "ro.product.device": "r8q",
        "ro.product.name": "r8qxx", "ro.soc.model": "SM8250", "ro.board.platform": "kona",
        "ro.multisim.simslotcount": "2", "persist.radio.multisim.config": "dsds",
        "ro.boot.flash.locked": "1", "ro.boot.vbmeta.device_state": "locked",
        "ro.boot.verifiedbootstate": "green", "sys.oem_unlock_allowed": "0",
        "ro.bootloader": "G780GXXS3CVJ1", "ro.build.PDA": "G780GXXS3CVJ1",
        "ro.boot.revision": "6", "ro.boot.dtb_idx": "0", "ro.boot.dtbo_idx": "3",
        "ro.csc.sales_code": "ZTO", "ro.build.version.security_patch": "2022-10-01",
        "ro.boot.warranty_bit": "0",
    },
}


class UnlockStateTest(unittest.TestCase):
    def setUp(self):
        self.current = copy.deepcopy(LOCKED)
        self.current["properties"]["sys.oem_unlock_allowed"] = "1"

    def check(self, status):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / n for n in ("original", "private-current")]
            for path, report in zip(files, (LOCKED, self.current)):
                path.write_text(json.dumps(report))
            call = subprocess.run([sys.executable, TOOL, *files], text=True,
                                  capture_output=True, timeout=10)
            self.assertEqual(call.returncode, status, call.stderr)
            self.assertNotIn("private", call.stdout + call.stderr)
            if status == 1:
                self.assertEqual(call.stdout, "")
                return
            result = json.loads(call.stdout)
            self.assertFalse(result["flash_authorized"])
            self.assertFalse(result["kg_or_frp_verified"])
            return result

    def test_permission_and_inconsistent_states_are_not_unlock(self):
        self.assertEqual(self.check(2)["bootloader"], "locked")
        props = self.current["properties"]
        props["ro.boot.flash.locked"] = "0"
        self.assertEqual(self.check(2)["bootloader"], "inconsistent_or_unknown")
        props["ro.boot.vbmeta.device_state"] = "unlocked"
        props["ro.boot.verifiedbootstate"] = "orange"
        self.assertEqual(self.check(0)["bootloader"], "unlocked")
        props["sys.oem_unlock_allowed"] = "0"
        self.assertFalse(self.check(2)["oem_permission"])

    def test_no_reuse_after_firmware_layout_or_target_change(self):
        for key, value in (("ro.product.model", "SM-G781B"), ("ro.boot.revision", None),
                           ("ro.build.PDA", "private"), ("ro.boot.slot_suffix", "_a"),
                           ("ro.boot.dtbo_idx", "6"), ("ro.product.vendor.model", "SM-G780F")):
            with self.subTest(key=key):
                self.current["properties"] = {**LOCKED["properties"], key: value}
                self.check(1)
        self.current["properties"] = LOCKED["properties"]
        self.current["partitions"]["boot"]["kib"] = 4096
        self.check(1)
        del self.current["partitions"]["recovery"]
        self.check(1)
