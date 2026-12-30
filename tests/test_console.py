"""Physical console behaviour with temporary credentials and synthetic input."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/console"))
import hub
from controls import Contacts, Lock, Keyboard


class ConsoleTest(unittest.TestCase):
    def test_first_touch_is_scaled_on_syn_report_and_lift_does_not_repeat(self):
        contacts = Contacts(0, 4095, 0, 4095)
        events = [(3, 57, 98), (3, 53, 2048), (3, 54, 1024), (0, 0, 0),
                  (3, 54, 2048), (0, 0, 0), (3, 57, -1), (0, 0, 0), (0, 0, 0)]
        results = [contacts.event(*event) for event in events]
        self.assertEqual([r for r in results if r],
                         [("down", 540, 600), ("move", 540, 1200), ("up", 540, 1200)])

    def test_second_finger_and_dropped_stream_never_submit_a_key(self):
        contacts = Contacts(0, 1079, 0, 2399)
        events = [(3, 57, 7), (3, 53, 1079), (3, 54, 2399), (0, 0, 0),
                  (3, 47, 1), (3, 57, 8), (3, 53, 30), (0, 0, 0),
                  (0, 3, 0), (0, 0, 0), (3, 57, -1), (0, 0, 0)]
        results = [contacts.event(*event) for event in events]
        self.assertEqual([r[0] for r in results if r], ["down", "cancel"])
        self.assertEqual(results[3][1:], (1079, 2399))

    def test_private_pin_rate_limit_expiry_and_change(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(hub, "PIN", Path(temp)/"pin"):
            gate = Lock()
            self.assertFalse(gate.configured())
            self.assertFalse(gate.try_pin("012345", 1))
            hub.save_pin("012345")
            self.assertTrue(gate.configured())
            self.assertEqual(hub.PIN.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b"012345", hub.PIN.read_bytes())
            for i in range(5):
                self.assertFalse(gate.try_pin("999999", i + 2))
            self.assertFalse(gate.try_pin("012345", 7))
            self.assertTrue(gate.try_pin("012345", 70))
            self.assertTrue(gate.open(71))
            self.assertFalse(gate.open(500))
            self.assertTrue(gate.try_pin("012345", 510))
            hub.save_pin("654321")
            self.assertFalse(gate.open(511))
            hub.PIN.chmod(0o644)
            self.assertFalse(gate.try_pin("654321", 512))

    def test_keyboard_symbols_control_and_shift_are_one_shot(self):
        k = Keyboard()
        self.assertIsNone(k.press("Ctrl"))
        self.assertEqual(k.press("c"), ("c", True))
        self.assertEqual(k.press("d"), ("d", False))
        k.press("Shift")
        self.assertEqual(k.press("a"), ("A", False))
        self.assertEqual(k.press("b"), ("b", False))
        k.press("123")
        chars = set(key for row in k.rows() for key, _ in row)
        k.press("Shift")
        chars.update(key for row in k.rows() for key, _ in row)
        self.assertTrue(set("0123456789|&>(){}[]~\\$#@!%+-_/:=.,*'\";?^\u0060") <= chars)
