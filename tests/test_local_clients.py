"""An isolated development client must never inherit the operator's accounts."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

COMMAND = Path(__file__).resolve().parents[1] / "lab/guest/clients-local"


class LocalClients(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(COMMAND))

    def test_only_offline_guest_and_non_root(self):
        check = self.module["allowed"]
        for user, boot, board in ((0, "r8q.lab", b"linux,dummy-virt"),
                                  (1000, "r8q.lab=1", b"linux,dummy-virt"),
                                  (1000, "r8q.lab", b"samsung,r8q"),
                                  (1000, "r8q.lab", b"linux,dummy-virt-other")):
            self.assertFalse(check(user, boot, board))
        self.assertTrue(check(1000, "console=x r8q.lab", b"linux,dummy-virt\0"))

    def test_clean_environment_and_ephemeral_home(self):
        with patch.dict("os.environ", {"GH_TOKEN": "never-copy", "SUPABASE_ACCESS_TOKEN": "never-copy",
                                       "VERCEL_TOKEN": "never-copy", "AI_MEMORY_AUTH_TOKEN": "never-copy"}):
            env = self.module["environment"](Path("/tmp/lab"))
        self.assertNotIn("never-copy", env.values())
        self.assertEqual(env["HOME"], "/tmp/lab")
        self.assertEqual(env["AI_MEMORY_DATA_DIR"], "/tmp/lab/data")

    def test_project_requires_config_and_one_local_migration(self):
        check = self.module["check_project"]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "migrations").mkdir()
            (path / "config.toml").write_text('project_id="offline"\n[db]\nport=54322\n')
            with self.assertRaises(ValueError):
                check(path)
            (path / "migrations/20261222010101_r8q_probe.sql").touch()
            check(path)
            file = path / "migrations/20261222010101_r8q_probe.sql"
            file.write_text("unexpected SQL")
            with self.assertRaises(ValueError):
                check(path)
            file.write_text("")
            (path / "migrations/20261222010102_r8q_probe.sql").touch()
            with self.assertRaises(ValueError):
                check(path)
