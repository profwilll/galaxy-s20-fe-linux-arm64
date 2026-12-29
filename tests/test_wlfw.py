"""Exercise the narrow WLAN status subscription used on the actual QCA6390."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import wlfw


class WlanClientTest(unittest.TestCase):
    def test_request_matches_the_successful_handset_subscription(self):
        self.assertEqual(wlfw.LOOKUP.hex(), "0a00000045000000010100000000000000000000")
        self.assertEqual(wlfw.REGISTER.hex(),
                         "0001002000130010010001150400445138521701000118010001")

    def test_only_the_local_name_server_can_announce_the_right_service(self):
        state = wlfw.Listener(1)
        control = (1, 0xfffffffe)
        peer = (7, 1)
        announce = struct.pack("<5I", 4, 69, 257, *peer)
        for invalid in [announce[:19], announce + b"\0", bytes(20),
                        struct.pack("<5I", 4, 69, 1, *peer),
                        struct.pack("<5I", 4, 69, 257, 1, 1),
                        struct.pack("<5I", 4, 68, 257, *peer)]:
            self.assertIsNone(state.receive(invalid, control))
        self.assertIsNone(state.receive(announce, peer))
        self.assertEqual(state.receive(announce, control), (wlfw.REGISTER, peer))
        self.assertIsNone(state.receive(announce, control))
        ack = bytes.fromhex("02010020001200020400000000001008000000000000000000")
        self.assertIsNone(state.receive(ack, (7, 9)))
        self.assertFalse(state.registered)
        state.receive(ack, peer)
        self.assertTrue(state.registered)
        state.receive(struct.pack("<5I", 5, 69, 257, *peer), control)
        self.assertIsNone(state.peer)
        self.assertFalse(state.registered)
        self.assertEqual(state.receive(announce, control), (wlfw.REGISTER, peer))

    def test_bad_response_never_confirms_registration(self):
        for packet in ("0201002000070002040001000000", "0201002000070002ff0000000000",
                       "02010020000700020400", "02010020000000"):
            state = wlfw.Listener(1)
            state.receive(struct.pack("<5I", 4, 69, 257, 7, 1), state.control)
            with self.assertRaises(ValueError):
                state.receive(bytes.fromhex(packet), (7, 1))
            self.assertFalse(state.registered)
