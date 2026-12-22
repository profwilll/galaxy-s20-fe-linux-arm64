"""No real gadget, port, disk or attached handset."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))
import early_usb


def example():
    lines = ["Linux version 6.18.70-r8q-usb-lab", "R8Q_EARLY_USB_START"]
    for i in [1, 2]:
        record = {"arch": "aarch64", "verified_bytes": 4194304,
                  "mem_available_kib": 456789, "uptime_s": i + 6}
        lines.extend([f"R8Q_BOUND_{i}", f"R8Q_ACM_{i}=" + json.dumps(record), f"R8Q_DETACHED_{i}"])
    lines.append("R8Q_EARLY_USB_OK")
    return "\r\n".join(lines)


class EarlyUSB(unittest.TestCase):
    def test_two_fresh_readbacks_and_detaches(self):
        self.assertEqual([entry["uptime_s"] for entry in early_usb.verify(example())], [7, 8])

    def test_incomplete_corrupt_or_stale_results_cannot_pass(self):
        data = example()
        for before, after in [("R8Q_BOUND_1", ""), ("R8Q_ACM_2=", "R8Q_ACM_1="),
                              ("R8Q_DETACHED_1", "R8Q_DETACHED_2"), ("R8Q_EARLY_USB_START", ""),
                              ("R8Q_EARLY_USB_OK", ""), ('"uptime_s": 8', '"uptime_s": 7'),
                              ('"uptime_s": 8', '"uptime_s": true'), ("aarch64", "x86_64"),
                              ("4194304", "0"), ("456789", "-2"), ("={", "=!!")]:
            with self.subTest(change=before), self.assertRaises(ValueError):
                early_usb.verify(data.replace(before, after, 1))
        with self.assertRaises(ValueError):
            early_usb.verify(data + "\n" + data)
