"""Compile a tiny stand-in tree and compare it with synthetic built-in aliases."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import driver_audit as da


class Drivers(unittest.TestCase):
    def test_canonical_and_suffix_aliases_only(self):
        aliases = da.aliases(b"rtc_pm8xxx.alias=of:N*T*Cqcom,pm8941-rtc\0"
                             b"rtc_pm8xxx.alias=of:N*T*Cqcom,pm8941-rtcC*\0"
                             b"other.alias=of:N*T*Cqcom,pm8941-rtcC*\0"
                             b"wrong.alias=of:NfooT*Cqcom,pm8941-rtc\0"
                             b"glob.alias=of:N*T*Cqcom,pm8941-*\0"
                             b"other.alias=pci:deadbeef\0")
        self.assertEqual(aliases, {"qcom,pm8941-rtc": {"rtc_pm8xxx", "other"}})

    def test_missing_disabled_and_wrong_driver_fail(self):
        contract = {"/clock": ("qcom,rtc", "rtc_pm8xxx")}
        with self.assertRaisesRegex(ValueError, "clock"):
            da.verify({}, contract)
        for compatible, drivers in (("other", ["rtc_pm8xxx"]), ("qcom,rtc", []),
                                    ("qcom,rtc", ["fake"])):
            with self.subTest(drivers=drivers), self.assertRaisesRegex(ValueError, "clock"):
                da.verify({"/clock": {"compatible": [compatible], "drivers": drivers}}, contract)
        da.verify({"/clock": {"compatible": ["qcom,rtc"], "drivers": ["rtc_pm8xxx"]}}, contract)

    def test_strict_strings(self):
        self.assertEqual(da.strings("61 00 62 00"), ["a", "b"])
        self.assertEqual(da.strings("-"), [])
        for value in ("61", "61 0 0", "0", "", "ff 0", "100 0"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                da.strings(value)

    @unittest.skipUnless(shutil.which("dtc") and shutil.which("fdtget"), "run in builder")
    def test_active_subtrees_and_fallback_aliases(self):
        dts = b'''/dts-v1/;
        / {
            compatible = "samsung,r8q", "qcom,sm8250";
            a { status = "ok"; compatible = "vendor,new", "vendor,old"; };
            b { status = "disabled"; c { status = "okay"; compatible = "hidden"; }; };
            d { status = "reserved"; };
            e { compatible = "vendor,newer"; };
        };
        '''
        with tempfile.TemporaryDirectory() as tmp:
            dtb = Path(tmp) / "test.dtb"
            subprocess.run(["dtc", "-I", "dts", "-O", "dtb", "-o", dtb], input=dts, check=True)
            nodes, ignored = da.scan(dtb, {"vendor,old": {"driver"}, "vendor,new": {"specific"}})
        self.assertEqual(set(nodes), {"/", "/a", "/e"})
        self.assertEqual(ignored, 2)
        self.assertEqual(nodes["/a"]["drivers"], ["driver", "specific"])
        self.assertEqual(nodes["/e"]["drivers"], [])
        self.assertEqual(nodes["/"]["compatible"], ["samsung,r8q", "qcom,sm8250"])


if __name__ == "__main__":
    unittest.main()
