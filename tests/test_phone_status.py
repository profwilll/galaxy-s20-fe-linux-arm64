"""Only typed metrics and fixed check names may leave the native status report."""
import json
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import phone_status as phone


class PhoneStatusTest(unittest.TestCase):
    def test_tunnel_requires_online_node_with_no_known_alerts(self):
        data = {"BackendState": "Running", "Self": {"Online": True}}
        self.assertTrue(phone.tunnel(data))
        for change in [{"Self": None}, {"Self": {"Online": 1}},
                       {"BackendState": "NeedsLogin"}, {"Health": ["private message"]}]:
            self.assertFalse(phone.tunnel({**data, **change}))
        self.assertFalse(phone.tunnel(phone.record("not authenticated")))

    def test_history_uses_uptime_across_wall_clock_steps(self):
        a = {"arch": "aarch64", "uptime_s": 18, "battery_pct": 85,
             "battery_deci_c": 320, "mem_available_kib": 34000, "epoch_s": 50000}
        b = {**a, "uptime_s": 82, "epoch_s": 100, "battery_deci_c": 342, "battery_pct": 83}
        text = "\n".join(["Started monitoring", json.dumps(b), "{", json.dumps(a),
                          json.dumps({**b, "arch": "x86_64", "uptime_s": 2000})])
        report = phone.history(text)
        self.assertEqual(report["samples"], 2)
        self.assertEqual(report["battery_pct"], [83, 85])
        self.assertEqual(report["battery_deci_c"], [320, 342])
        self.assertEqual(report["span_s"], 64)
        self.assertEqual(report["longest_gap_s"], 64)
        self.assertIsNone(report["soc_max_milli_c"])
        self.assertTrue(phone.recent({"uptime_s": 114}, report))
        self.assertFalse(phone.recent({"uptime_s": 233}, report))
        self.assertFalse(phone.recent({"uptime_s": 10}, report))
        self.assertFalse(phone.recent({"uptime_s": 100}, phone.history("")))

    def test_no_address_or_untrusted_string_in_output(self):
        secret = "PRIVATE_NETWORK_OR_DEVICE"
        data = {**dict.fromkeys(phone.METRICS, 1), "arch": "aarch64", "ssid": secret}
        tail = {"BackendState": "Running", "Self": {"Online": True, "DNSName": secret}}

        def command(*args):
            if args[0] == "systemctl":
                if args[1] == "is-active":
                    return "\n".join(["active"] * len(phone.UNITS))
                return "running"
            return {"tailscale": json.dumps(tail), "journalctl": json.dumps(data),
                    "r8q-health": json.dumps(data), "timedatectl": "yes",
                    "findmnt": "/dev/sda36 ext4", "ip": "wlan0 inet " + secret}[args[0]]

        def read(path):
            return {"health": "Good", "status": secret, "operstate": "up"}[Path(path).name]

        marker = SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=0, st_size=33)
        with patch.object(phone, "run", side_effect=command), patch.object(phone, "read", read), \
                patch.object(Path, "lstat", return_value=marker):
            self.assertTrue(phone.inspect()["ready"])
            data["battery_pct"] = secret
            data["battery_uv"] = True
            tail["Health"] = [secret]
            marker.st_mode = stat.S_IFLNK | 0o777
            report = phone.inspect()
        self.assertFalse(report["ready"])
        self.assertFalse(report["checks"]["permanent_root_marker"])
        self.assertFalse(report["checks"]["sensors"])
        self.assertIsNone(report["charge"])
        self.assertIsNone(report["current"]["battery_uv"])
        self.assertNotIn(secret, json.dumps(report))

    def test_missing_program_or_unit_state_fails_closed(self):
        with patch.object(phone.subprocess, "run", side_effect=OSError):
            self.assertEqual(phone.run("missing"), "")
            report = phone.inspect()
        self.assertFalse(report["ready"])
        self.assertFalse(any(report["active"].values()))
