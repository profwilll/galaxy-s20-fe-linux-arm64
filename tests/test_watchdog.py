"""Disallow evidence based only on a process restart or untrusted job messages."""
from pathlib import Path
import runpy
import unittest


class WatchdogTest(unittest.TestCase):
    def setUp(self):
        self.lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "lab/guest/watchdog"))
        self.state = {"NRestarts": "1", "Result": "success", "ActiveState": "active",
                      "MainPID": "602", "WatchdogUSec": "30s", "UnitFileState": "enabled"}
        self.events = [
            {"_PID": "601", "MESSAGE": "R8Q_COMMIT 1"},
            {"_PID": "1", "MESSAGE": "Job failed", "UNIT_RESULT": "watchdog"},
            {"_PID": "602", "MESSAGE": "R8Q_COMMIT 2"},
            {"_PID": "602", "MESSAGE": "R8Q_SPACE_RECOVERED"},
            {"_PID": "602", "MESSAGE": "R8Q_LIVE"},
        ]

    def test_only_the_manager_can_report_a_watchdog_failure(self):
        verify = self.lab["validate"]
        verify(self.state, self.events)
        for changes in ({"NRestarts": "2"}, {"Result": "timeout"}, {"MainPID": "601"},
                        {"WatchdogUSec": "0"}, {"ActiveState": "failed"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify(self.state | changes, self.events)
        for index, changes in [(0, {"_PID": "602"}), (1, {"_PID": "601"}),
                               (1, {"UNIT_RESULT": "exit-code"}), (2, {"MESSAGE": "R8Q_COMMIT 1"}),
                               (2, {"_PID": "603"}), (3, {"_PID": "601"}), (4, {"_PID": "601"})]:
            events = self.events.copy()
            events[index] = events[index] | changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify(self.state, events)
        for events in (self.events[:-1], self.events * 2, self.events[::-1], self.events[:3] + self.events[4:]):
            with self.assertRaises(ValueError):
                verify(self.state, events)

    def test_require_an_exact_scratch_mount_before_allocating(self):
        from unittest.mock import patch
        with patch("os.statvfs") as usage, patch("pathlib.Path.read_text") as mounts:
            mounts.return_value = "tmpfs /run/r8q-quota-copy tmpfs rw 0 0\n"
            usage.return_value.f_frsize = 4096
            usage.return_value.f_blocks = 256
            with self.assertRaises(ValueError):
                self.lab["quota_volume"]()
            mounts.return_value = "tmpfs /run/r8q-quota tmpfs rw 0 0\n"
            self.assertEqual(self.lab["quota_volume"](), Path("/run/r8q-quota"))
            usage.return_value.f_blocks += 1
            with self.assertRaises(ValueError):
                self.lab["quota_volume"]()
            mounts.return_value = "disk /run/r8q-quota ext4 rw 0 0\n"
            usage.return_value.f_blocks = 256
            with self.assertRaises(ValueError):
                self.lab["quota_volume"]()

    def test_require_exactly_five_failed_attempts_before_rate_limit(self):
        verify = self.lab["validate_burst"]
        status = {"Result": "exit-code", "ActiveState": "failed", "UnitFileState": "enabled",
                  "ExecMainStatus": "42", "StartLimitBurst": "5", "NRestarts": "5",
                  "StartLimitIntervalUSec": "5min"}
        starts = [{"_PID": str(500 + i), "MESSAGE": "R8Q_CRASH"} for i in range(5)]
        stop = {"_PID": "1", "MESSAGE": "r8q-job@burst.service: Start request repeated too quickly."}
        events = starts + [stop]
        verify(status, events)
        for invalid in (starts, starts[:4] + [stop], events * 2, starts[:1] * 5 + [stop],
                        starts + [stop | {"_PID": "500"}], [stop] + starts,
                        starts + [stop | {"MESSAGE": "unrelated"}]):
            with self.assertRaises(ValueError):
                verify(status, invalid)
        for field in status:
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(status | {field: "unknown"}, events)
