"""Observe enumeration changes without touching the USB transport or publishing IDs."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


class WatchTest(unittest.TestCase):
    def test_samsung_composite_overrides_both_strings_only_on_acm(self):
        from usb_watch import snapshot
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dev = base / "2-1"
            dev.mkdir()
            attrs = dict(idVendor="1d6b", idProduct="0104", manufacturer="SAMSUNG",
                         product="SAMSUNG_Android", bDeviceClass="02", bNumInterfaces=" 2")
            for name, value in attrs.items():
                (dev / name).write_text(value + "\n")
            self.assertEqual(snapshot(base), {"state": "absent"})
            self.assertEqual(snapshot(base, dev.name), {"state": "enumerated", "usb_id": "1d6b:0104"})
            for name, value in dict(manufacturer="r8q", product="r8q bringup",
                                    bDeviceClass="00", bNumInterfaces="3", idProduct="0105").items():
                (dev / name).write_text(value)
                self.assertEqual(snapshot(base, dev.name), {"state": "other"})
                (dev / name).write_text(attrs[name])

    def test_follow_one_physical_port_through_a_native_boot(self):
        from usb_watch import snapshot
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dev = base / "1-3.2"
            dev.mkdir()
            for attr, value in (("idVendor", "1d6b"), ("idProduct", "0104"),
                                ("manufacturer", "r8q"), ("product", "r8q bringup")):
                (dev / attr).write_text(value)
            self.assertEqual(snapshot(base), {"state": "absent"})
            self.assertEqual(snapshot(base, "1-2"), {"state": "absent"})
            self.assertEqual(snapshot(base, dev.name), {"state": "enumerated", "usb_id": "1d6b:0104"})
            (dev / "product").write_text("do not disclose another device")
            self.assertEqual(snapshot(base, dev.name), {"state": "other"})
            with self.assertRaises(ValueError):
                snapshot(base, "../1-3.2")

    def test_absent_unique_ambiguous_and_redaction(self):
        from usb_watch import snapshot
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(snapshot(base), {"state": "absent"})
            for index, vendor in enumerate(["8086", "04e8", "04e8"]):
                dev = base / str(index)
                dev.mkdir()
                (dev / "serial").write_text("do-not-read")
                (dev / "idVendor").write_text(vendor)
                (dev / "idProduct").write_text("6860")
                if index == 0:
                    self.assertEqual(snapshot(base), {"state": "absent"})
                elif index == 1:
                    self.assertEqual(snapshot(base), {"state": "enumerated", "usb_id": "04e8:6860"})
                else:
                    self.assertEqual(snapshot(base), {"state": "ambiguous"})

    def test_report_product_value_without_claiming_a_mode(self):
        from usb_watch import snapshot
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            path.mkdir()
            (path / "idVendor").write_text("04e8")
            (path / "idProduct").write_text("685d")
            self.assertEqual(snapshot(path.parent), {"state": "enumerated", "usb_id": "04e8:685d"})
            (path / "idProduct").write_text("malformed")
            self.assertEqual(snapshot(path.parent), {"state": "incomplete"})
