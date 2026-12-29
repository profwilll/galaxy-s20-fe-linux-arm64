"""Exercise the finite SSH survey with private data, gaps and restarts."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import phone_observe as survey


BOOT = "98765432-1111-2222-3333-987654321abc"


def source(i=0, **fields):
    data = dict.fromkeys(survey.METRICS, 1)
    data.update(arch="aarch64", battery_deci_c=347, soc_max_milli_c=41500, uptime_s=123 + 60 * i)
    data.update(fields)
    return BOOT + "\nrunning\n0\nGood\nNot charging\n" + json.dumps(data)


def sample(i):
    return dict(sample=i, elapsed_s=60 * i, **survey.decode(source(i), BOOT)[1])


class PhoneObserve(unittest.TestCase):
    def test_config_and_connection_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            config.touch()
            config.chmod(0o644)
            with self.assertRaises(ValueError):
                survey.command(config)
            config.chmod(0o600)
            args = survey.command(config)
            self.assertIn("-oControlPath=none", args)
            self.assertIn("-oStrictHostKeyChecking=yes", args)
            self.assertIn("-oBatchMode=yes", args)
            link = Path(tmp) / "link"
            link.symlink_to(config)
            with self.assertRaises(ValueError):
                survey.command(link)

    def test_private_fields_never_appear_in_report(self):
        secret = "private_network_identifier"
        baseline, data = survey.decode(source(ssid=secret).replace("Not charging", secret), None)
        self.assertEqual(baseline, BOOT)
        self.assertEqual(data["charge"], "Unknown")
        row = dict(data, sample=0, elapsed_s=0)
        self.assertNotIn(secret, json.dumps(row))
        self.assertNotIn(BOOT, json.dumps(row))
        report = survey.summarize([{**row, "device_id": secret}], 0)
        self.assertNotIn(secret, json.dumps(report))
        self.assertTrue(report["all_checks_passed"])
        self.assertFalse(survey.decode(source(), "another")[1]["same_boot"])
        for invalid in [source(arch="armv7"), source(usb_online=True), source(battery_uv=secret),
                        source().replace(BOOT, secret), "malformed"]:
            with self.assertRaises(ValueError):
                survey.decode(invalid, None)

    def test_complete_hour_gaps_restarts_and_health(self):
        rows = [sample(i) for i in range(61)]
        result = survey.summarize(rows, 60)
        self.assertTrue(result["all_checks_passed"])
        self.assertEqual(result["successful"], 61)
        self.assertEqual(result["elapsed_s"], 3600)
        self.assertEqual(result["longest_gap_s"], 60)
        self.assertFalse(survey.summarize(rows[:-1], 60)["all_checks_passed"])
        for change in [dict(same_boot=False), dict(radio_restarts=1), dict(running=False),
                       dict(healthy=False), dict(connection=False), dict(uptime_s=123),
                       dict(battery_deci_c=420), dict(soc_max_milli_c=82000), dict(elapsed_s=75)]:
            pair = [rows[0], {**rows[1], **change}]
            self.assertFalse(survey.summarize(pair, 1)["all_checks_passed"])
        for change in [dict(elapsed_s=float("nan")), dict(connection=1), dict(charge="secret"),
                       dict(sample=2), dict(healthy="ok"), dict(mem_available_kib=False)]:
            with self.assertRaises(ValueError):
                survey.summarize([rows[0], {**rows[1], **change}], 1)

    def test_timeout_stays_visible_and_cutoff_stops_the_run(self):
        results = [subprocess.TimeoutExpired("ssh", 24), source(1), source(2, battery_deci_c=420)]
        with patch.object(survey.subprocess, "check_output", side_effect=results), \
                patch.object(survey.time, "sleep"), \
                patch.object(survey.time, "monotonic", side_effect=[0, 0, 0, 1, 60, 61, 120]):
            rows = list(survey.observe(["ssh"], 60))
        self.assertEqual(rows[0], dict(sample=0, elapsed_s=0, connection=False))
        self.assertEqual(len(rows), 3)
        self.assertEqual(survey.summarize(rows, 60)["successful"], 2)
