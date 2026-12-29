"""Check the Node-to-Python handoff without installing packages on the host."""
from contextlib import closing
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


CHECK = runpy.run_path(str(Path(__file__).with_name("phone_packages.py")))


class PhonePackages(unittest.TestCase):
    def test_only_the_expected_database_is_accepted(self):
        read = CHECK["read_total"]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / "test ?#%.db"
            with self.assertRaises(sqlite3.OperationalError):
                read(base)
            self.assertFalse(base.exists())
            with closing(sqlite3.connect(base)) as db:
                db.execute("CREATE TABLE builds(total INTEGER)")
                with self.assertRaises(ValueError):
                    read(base)
                db.execute("INSERT INTO builds VALUES (42)")
                db.commit()
                before = base.read_bytes()
                self.assertEqual(read(base), 42)
                self.assertEqual(base.read_bytes(), before)
                db.execute("INSERT INTO builds VALUES (42)")
                db.commit()
                with self.assertRaises(ValueError):
                    read(base)

    def test_refuse_an_ordinary_host_or_agent_login(self):
        with patch.object(CHECK["os"], "geteuid", return_value=1000), \
                patch.object(CHECK["subprocess"], "run") as run:
            with self.assertRaisesRegex(SystemExit, "isolated CVJ1 workload"):
                CHECK["main"]()
            run.assert_not_called()
