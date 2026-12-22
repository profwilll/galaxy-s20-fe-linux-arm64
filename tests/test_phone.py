"""Exercise the command as a consumer with a fake USB/ADB boundary."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

USB = "private-serial device usb:1-2 product:r8qxx model:SM_G780G device:r8q transport_id:5"
VALID = """ro.product.model=SM-G780G
ro.product.vendor.model=SM-G780G
ro.product.device=r8q
ro.product.name=r8qxx
ro.boot.em.model=SM-G780G
ro.soc.model=SM8250
ro.board.platform=kona
ro.product.cpu.abilist=arm64-v8a,armeabi-v7a
ro.multisim.simslotcount=2
persist.radio.multisim.config=dsds
ro.bootloader=G780GXXS3CVJ1
ro.boot.flash.locked=1
ro.boot.verifiedbootstate=green
ro.boot.vbmeta.device_state=locked
sys.oem_unlock_allowed=0
ro.build.version.release=12
ro.serialno=private-serial
arch=aarch64
mem_kib=7806028
part=boot sda23
size=sda23 65536
part=userdata sda36
size=sda36 237370348
part=unknown INJECT
logical=system
wifi=associated
"""

class PhoneTest(unittest.TestCase):
    def probe(self, facts=VALID, devices=USB, kernel=None):
        with tempfile.TemporaryDirectory() as directory:
            if kernel is not None:
                import gzip
                (Path(directory) / "stock.gz").write_bytes(gzip.compress(kernel.encode()))
            adb = Path(directory) / "adb"
            adb.write_text("""#!/bin/sh
case "$*" in
'devices -l') printf 'List of devices attached\\n%s\\n' "$USB" ;;
'-t 5 shell sh -s') cat >/dev/null; printf '%s' "$FACTS" ;;
'-t 5 exec-out cat /proc/config.gz') cat "$(dirname "$0")/stock.gz" ;;
*) exit 42 ;;
esac
""")
            adb.chmod(0o700)
            env = dict(os.environ, PATH=directory + os.pathsep + os.environ["PATH"],
                       USB=devices, FACTS=facts)
            cmd = [sys.executable, str(ROOT / "tools/phone.py"), "probe"]
            out = subprocess.run(cmd, capture_output=True, env=env, text=True, timeout=10)
            self.assertNotIn("private-serial", out.stdout + out.stderr)
            return out

    def test_exact_model_joins_blocks_without_publishing_unknown_fields(self):
        result = self.probe()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("INJECT", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["partitions"]["boot"], {"block": "sda23", "kib": 65536})
        self.assertTrue(data["target_candidate"])
        self.assertFalse(data["flash_authorized"])
        self.assertIsNone(data["stock_config"])

    def test_wlan_pci_pair_is_optional_and_only_numeric_ids_are_reported(self):
        for value in ("17cb:1101", "17cb:1103", "0000:ffff", "17cb:1101:extra", "hostname", ""):
            with self.subTest(value=value):
                result = self.probe(VALID + "wlan_pci_id=" + value + "\n")
                self.assertEqual(result.returncode, 0)
                expected = value if value in {"17cb:1101", "17cb:1103", "0000:ffff"} else None
                self.assertEqual(json.loads(result.stdout)["observations"]["wlan_pci_id"], expected)

    def test_optional_idle_data_is_numeric_bounded_and_separate_from_identity(self):
        for flag, expected in (("Y", True), ("N", False), ("0", False), ("1", True),
                               ("INJECT", None), ("", None)):
            data = self.probe(VALID + "lpm_sleep_disabled=" + flag + "\n"
                              "idle_cpu=0 1 241 960000 531 3934 0\n"
                              "idle_cpu=7 3 0 - - - 1\nidle_cpu=5 1 - - - - -\n"
                              "idle_cpu=7 8 0 0 0 0 1\nidle_cpu=8 0 1 2 3 4 1\n"
                              "idle_cpu=1 2 -1 1 2 3 0\nidle_cpu=3 0 INJECT 0 0 0 0\n"
                              "idle_cpu=4 1 18446744073709551616 0 - - 1\n")
            self.assertEqual(data.returncode, 0, data.stderr)
            self.assertNotIn("INJECT", data.stdout)
            values = json.loads(data.stdout)["idle"]
            self.assertIs(values["sleep_disabled"], expected)
            self.assertEqual(values["cpus"], {
                "0": {"1": {"usage": 241, "time_us": 960000, "latency_us": 531,
                            "residency_us": 3934, "disabled": False}},
                "7": {"3": {"usage": 0, "time_us": None, "latency_us": None,
                            "residency_us": None, "disabled": True}}})

    def test_idle_shell_filters_the_file_contents_before_transport(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            state = root / "devices/system/cpu/cpu4/cpuidle/state1"
            state.mkdir(parents=True)
            flag = root / "module/lpm_levels/parameters/sleep_disabled"
            flag.parent.mkdir(parents=True)
            flag.write_text("N\n")
            for key, value in {"usage": "14", "time": "65", "latency": "unrelated",
                               "disable": "0"}.items():
                (state / key).write_text(value + "\n")
            def sample():
                return subprocess.check_output(["sh", ROOT / "src/idle", root], text=True)
            self.assertEqual(sample(), "lpm_sleep_disabled=N\nidle_cpu=4 1 14 65 - - 0\n")
            flag.write_text("private-serial\n")
            (state / "usage").write_text("-7\n")
            self.assertEqual(sample(), "idle_cpu=4 1 - 65 - - 0\n")

    def test_inconsistent_vendor_variant_is_blocked_even_when_codename_matches(self):
        out = self.probe(VALID.replace("vendor.model=SM-G780G", "vendor.model=SM-G781B"))
        self.assertEqual(out.returncode, 2)
        self.assertIn("ro.product.vendor.model", json.loads(out.stdout)["model_mismatches"])

    def test_similar_or_incomplete_identity_cannot_pass(self):
        for bad in [VALID.replace("G780G", "G781B"), VALID.replace("G780G", "G780F"),
                    VALID.replace("r8qxx", "r8qxxx"), VALID.replace("SM8250", "unknown"),
                    VALID.replace("dsds", ""), VALID.replace("arm64-v8a", "")]:
            with self.subTest(bad=bad):
                out = self.probe(bad)
                self.assertEqual(out.returncode, 2)
                self.assertFalse(json.loads(out.stdout)["target_candidate"])

    def test_no_or_ambiguous_or_unauthorized_usb_fails_closed(self):
        for devices in ["", USB + "\n" + USB.replace("id:5", "id:6"),
                        USB.replace(" device ", " unauthorized "),
                        USB.replace(" usb:1-2", ""), USB.replace(" transport_id:5", "")]:
            with self.subTest(devices=devices):
                result = self.probe(devices=devices)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(result.stdout)

    def test_mixed_firmware_is_not_a_target(self):
        out = self.probe(VALID.replace("G780GXXS", "G781BXXS"))
        self.assertEqual(out.returncode, 2)
        self.assertIn("ro.bootloader", json.loads(out.stdout)["model_mismatches"])

    def test_other_pda_blocks_upload_candidate_even_with_matching_bootloader(self):
        result = self.probe(VALID + "ro.build.PDA=G781BXXS3CVJ1\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("ro.build.PDA", json.loads(result.stdout)["model_mismatches"])

    def test_vendor_board_and_power_flags_are_selected_without_other_kernel_data(self):
        flags = "CONFIG_MACH_R8Q_EUR_OPEN=y\nCONFIG_CHARGER_MAX77705=y\nCONFIG_CNSS_QCA6390=y\n"
        flags += "CONFIG_CHARGER_PCA9468=m\n# CONFIG_USB_CONFIGFS_ACM is not set\n"
        data = self.probe(kernel=flags + 'CONFIG_LOCALVERSION="private-serial"\n')
        stock = json.loads(data.stdout)["stock_config"]
        self.assertEqual(stock["MACH_R8Q_EUR_OPEN"], "y")
        self.assertEqual(stock["CHARGER_MAX77705"], "y")
        self.assertEqual(stock["CHARGER_PCA9468"], "m")
        self.assertEqual(stock["CNSS_QCA6390"], "y")
        self.assertEqual(stock["USB_CONFIGFS_ACM"], "n")
        self.assertNotIn("LOCALVERSION", stock)
