"""Test the deployed service contracts without changing the host's systemd."""
from configparser import ConfigParser
from pathlib import Path
import unittest

ETC = Path(__file__).resolve().parents[1] / "config" / "etc"


def unit(relative):
    parser = ConfigParser(interpolation=None, strict=False)
    parser.read(ETC / "systemd" / relative)
    return parser


class ProfileTest(unittest.TestCase):
    def test_crashed_jobs_have_private_state_and_bounded_retries(self):
        template = unit("system/r8q-job@.service")
        service = template["Service"]
        self.assertTrue(service.getboolean("DynamicUser"))
        self.assertTrue(service.getboolean("NoNewPrivileges"))
        self.assertEqual(service["ProtectSystem"], "strict")
        self.assertIn("%i", service["StateDirectory"])
        self.assertEqual(service["Restart"], "on-failure")
        self.assertGreater(template.getint("Unit", "StartLimitBurst"), 0)
        for resource in ("MemoryHigh", "MemoryMax", "CPUQuota", "TasksMax"):
            self.assertNotIn(service[resource], ("", "infinity"))

    def test_persistent_logs_are_capped_and_samples_scheduled(self):
        journal = unit("journald.conf.d/60-r8q.conf")["Journal"]
        self.assertEqual(journal["Storage"], "persistent")
        self.assertEqual(journal["SystemMaxUse"], "64M")
        timer = unit("system/r8q-health.timer")
        self.assertEqual(timer["Timer"]["OnUnitActiveSec"], "60s")
        self.assertEqual(timer["Install"]["WantedBy"], "timers.target")
        self.assertEqual(unit("system/r8q-health.service")["Service"]["ExecStart"],
                         "/usr/local/bin/r8q-health")

    def test_ssh_requires_operator_key_without_root_or_password_access(self):
        config = ETC / "ssh/sshd_config.d/00-r8q.conf"
        settings = dict(line.split(None, 1) for line in config.read_text().splitlines()
                        if line and not line.startswith("#"))
        self.assertEqual(settings["AllowUsers"], "operator")
        self.assertEqual(settings["AuthenticationMethods"], "publickey")
        for key in ("PermitRootLogin", "PasswordAuthentication",
                    "KbdInteractiveAuthentication", "PermitEmptyPasswords"):
            self.assertEqual(settings[key], "no")
