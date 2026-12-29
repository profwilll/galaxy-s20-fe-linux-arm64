"""Only typed metrics and fixed check names may leave the native status report."""
from contextlib import redirect_stdout
import io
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
    def test_binary_diagnostic_does_not_hide_a_valid_line(self):
        output = phone.run(sys.executable, "-c", r"import os; os.write(1, b'\xff\nok\n')")
        self.assertEqual(output.splitlines()[-1], "ok")

    def test_ssh_command_only_succeeds_for_an_identified_session(self):
        fp = "SHA256:" + "a" * 43
        peer = "192.0.2.8"
        machine = SimpleNamespace(machine="aarch64", release="4.19-r8q-debian")
        paths = {"/proc/cmdline": "r8q.target=G780GXXS3CVJ1", "/proc/1/comm": "systemd"}
        responses = {
            "ssh-keygen": f"256 {fp} private comment (ED25519)",
            "journalctl": f"Accepted publickey for operator from {peer} port 39210 ssh2: ED25519 {fp}",
        }
        for port, expected in [(39210, 1), (49215, None)]:
            env = {"SSH_CONNECTION": f"{peer} {port} 192.0.2.9 22"}
            with patch.object(phone.os, "uname", return_value=machine), \
                    patch.object(phone, "read", side_effect=paths.__getitem__), \
                    patch.object(phone, "run", side_effect=lambda name, *_: responses[name]), \
                    patch.object(sys, "argv", ["r8q-status", "--ssh"]), \
                    patch.dict(phone.os.environ, env), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(phone.main(), 0 if expected else 1)
            self.assertEqual(json.loads(output.getvalue()),
                             {"key_count": 1, "seen_this_boot": [1], "this_login": expected})

    def test_ssh_report_matches_client_and_port_without_printing_identifiers(self):
        first, second, unused = ("SHA256:" + c * 43 for c in "ABC")
        keys = "\n".join(f"256 {key} PRIVATE_CLIENT (ED25519)" for key in (first, second, unused))
        peer = "2001:db8::1"
        session = f"{peer} 50220 2001:db8::2 22"
        log = (f"Accepted publickey for operator from {peer} port 50220 ssh2: ED25519 {second}\n"
               f"Accepted publickey for operator from {peer} port 50221 ssh2: ED25519 {first}\n"
               f"Failed publickey for operator from {peer} port 50220 ssh2: ED25519 {unused}")
        with patch.object(phone, "run", side_effect=lambda command, *_: {
                "ssh-keygen": keys, "journalctl": log}[command]), \
                patch.dict(phone.os.environ, {"SSH_CONNECTION": session}):
            self.assertEqual(phone.ssh_logins(), {
                "key_count": 3, "seen_this_boot": [1, 2], "this_login": 2,
            })

    def test_ssh_never_guesses_a_key_for_an_ambiguous_login(self):
        key = "SHA256:" + "A" * 43
        row = f"256 {key} test (ED25519)"
        log = f"Accepted publickey for operator from 192.0.2.1 port 55001 ssh2: ED25519 {key}"
        other = log.replace(key, "SHA256:" + "B" * 43)
        session = "192.0.2.1 55001 192.0.2.2 22"
        for keys, records, conn in [(row + "\n" + row, log, session),
                                    (row, log + "\n" + other, session),
                                    (row, log, ""), (row, log, session.replace("55001", "55002")),
                                    ("", log, session), (row, "", session)]:
            with self.subTest(count=len(keys), records=len(records), connection=conn), \
                    patch.object(phone, "run", side_effect=lambda name, *_: {
                        "ssh-keygen": keys, "journalctl": records}[name]), \
                    patch.dict(phone.os.environ, {"SSH_CONNECTION": conn}):
                self.assertIsNone(phone.ssh_logins()["this_login"])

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
                patch.object(Path, "lstat", return_value=marker), \
                patch.object(Path, "is_file", return_value=True) as requested:
            healthy = phone.inspect()
            self.assertTrue(healthy["ready"])
            self.assertTrue(healthy["reboot_required"])
            requested.return_value = False
            data["battery_pct"] = secret
            data["battery_uv"] = True
            tail["Health"] = [secret]
            marker.st_mode = stat.S_IFLNK | 0o777
            report = phone.inspect()
        self.assertFalse(report["ready"])
        self.assertFalse(report["reboot_required"])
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
