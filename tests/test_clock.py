"""No network, clock changes or privileged test operations on the host."""
from pathlib import Path
import runpy
import struct
import unittest

CLOCK = Path(__file__).resolve().parents[1] / "lab/guest/clock-source"


class ClockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clock = runpy.run_path(str(CLOCK))

    def test_sntp_response_matches_the_one_client_request(self):
        sent = 0x9876543210FEDCBA
        for version in (3, 4):
            packet = bytes([version << 3 | 3]) + bytes(39) + sent.to_bytes(8)
            response = self.clock["answer"](packet, "192.168.78.2", 1893456000500000000)
            self.assertEqual(len(response), 48)
            self.assertEqual(response[:2], bytes([version << 3 | 4, 2]))
            ref, origin, received, transmitted = struct.unpack("!4Q", response[-32:])
            self.assertEqual(origin, sent)
            self.assertLess(ref, received)
            self.assertEqual(received, transmitted)
            self.assertEqual(received, (4102444800 << 32) + (1 << 31))

    def test_reject_wrong_peer_mode_version_or_size(self):
        packet = b"\x23" + bytes(46) + b"\x01"
        for peer, request in (("192.168.78.3", packet), ("192.168.78.2", packet[:-1]),
                              ("192.168.78.2", packet + bytes(1)), ("192.168.78.2", bytes(48)),
                              ("192.168.78.2", b"\x24" + packet[1:]),
                              ("192.168.78.2", b"\x13" + packet[1:])):
            self.assertIsNone(self.clock["answer"](request, peer, 1893456000000000000))

    def test_a_saved_clock_floor_is_distinct_from_fresh_network_time(self):
        t = 1_893_456_000

        def check(*fields):
            return self.clock["check_time"](t, *fields)

        self.assertEqual(check(False, False, t-14310, 0), "R8Q_CLOCK_BEHIND")
        self.assertEqual(check(True, False, t+110, t+101), "R8Q_CLOCK_FLOOR")
        for cold in (False, True):
            source = t + 1800 * cold
            self.assertEqual(check(cold, True, source+90, source+30), "R8Q_CLOCK_SYNCED")
        for case in ((False, False, t, t), (True, False, t+2, 0), (True, False, t-14400, t+30),
                     (False, True, t+1, 0), (True, True, t+57, t+55),
                     (True, True, t+1802, t+1803), (False, True, t+2700, t)):
            with self.subTest(case=case), self.assertRaises(ValueError):
                check(*case)

    def test_requires_isolated_vm_and_test_flags(self):
        dt = b"linux,dummy-virt\0"
        args = "r8q.wifi_test r8q.clock_test r8q.lab"
        kernel = "6.18.70-r8q-wifi-lab"
        check = self.clock["allowed"]
        self.assertTrue(check(dt, args, kernel))
        for board, flags, release in ((b"samsung,r8q\0", args, kernel),
                                      (dt, args, "6.18.70-r8q-board-lab"),
                                      (dt, args.replace("r8q.clock_test", "r8q.clock_test=1"), kernel),
                                      (dt, "r8q.clock_test", kernel)):
            self.assertFalse(check(board, flags, release))


if __name__ == "__main__":
    unittest.main()
