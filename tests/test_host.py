import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InventoryTest(unittest.TestCase):
    def test_inventory_counts_projects_without_reading_or_disclosing_project_data(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "confidential"
            folder.mkdir()
            (folder / ".git").mkdir()
            (folder / ".env").write_text("SECRET=never-print-this")
            (folder / "package.json").write_text('{"private":true,"name":"never-print-this"}')
            (folder / "supabase").mkdir()
            (Path(temp) / "alias").symlink_to(folder)
            result = subprocess.check_output([sys.executable, ROOT / "tools/host.py",
                                              "--projects", temp], text=True, timeout=30)
            for private in ("confidential", "never-print-this", temp):
                self.assertNotIn(private, result)
            data = json.loads(result)
            self.assertEqual(data["projects"]["git"], 1)
            self.assertEqual(data["projects"]["node"], 1)
            self.assertEqual(data["projects"]["supabase"], 1)
