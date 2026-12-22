"""Observe enumeration changes without touching the USB transport or publishing IDs."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


class WatchTest(unittest.TestCase):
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
