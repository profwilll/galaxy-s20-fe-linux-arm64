"""Offline checks of the program used by SSH and the local screen."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HUB = Path(__file__).resolve().parents[1] / "src/console/hub.py"
TOOLS = HUB.parents[2] / "tools"


class HubTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "work"
        self.root.mkdir()

    def repo(self, name):
        path = self.root / name
        (path / ".git").mkdir(parents=True)
        return path

    def hub(self, *args, answer="", check=True):
        return subprocess.run([sys.executable, "-I", str(HUB), *args], text=True,
                              input=answer, capture_output=True, timeout=10,
                              cwd=self.home, check=check,
                              env={"HOME": str(self.home), "PATH": str(self.home),
                                   "SUPABASE_ACCESS_TOKEN": "unused-test-value",
                                   "LANG": "C.UTF-8", "TERM": "dumb"})

    def test_public_menu_ignores_links_non_repos_and_terminal_controls(self):
        self.repo("projeto-b")
        self.repo("Projeto.A")
        self.repo("bad\x1b[2J")
        self.repo(".partial")
        (self.root / "ordinary").mkdir()
        (self.root / "link").symlink_to(self.root / "Projeto.A")
        self.assertEqual(self.hub("list").stdout.splitlines(), ["projeto-b", "Projeto.A"])

    def test_navigation_with_a_small_screen_and_no_server(self):
        path = self.repo("alpha")
        (path / "package.json").write_text('{"scripts":{"dev":"next dev"}}')
        output = self.hub(answer="99\n1\n0\n0\n").stdout
        for item in ("Projetos", "alpha", "Codex", "Terminal", "GitHub Copilot", "npm run dev"):
            self.assertIn(item, output)

    def test_no_shell_or_project_code_when_listing_or_selecting(self):
        path = self.repo("notes")
        (path / "package.json").write_text('{"scripts":{"dev":42}}')
        self.assertNotIn("npm run dev", self.hub(answer="1\n0\n0\n").stdout)
        for project, tool in [("../work/notes", "shell"), ("notes", "dev"),
                              ("notes", "shell; false"), (".", "codex")]:
            self.assertNotEqual(self.hub("open", project, tool, check=False).returncode, 0)

    def test_reconnect_attaches_existing_session_without_resending_keys(self):
        self.repo("a.b")
        self.repo("a-b")
        tmux = self.home / "tmux"
        tmux.write_text(f"""#!{sys.executable}
import json,pathlib,sys
home=pathlib.Path.home()
with (home/'calls').open('a') as f:
 print(json.dumps(sys.argv[1:]),file=f)
if 'list-sessions' in sys.argv:
 print('hub')
 if (home/'saved').exists():
  print((home/'saved').read_text())
if 'new-session' in sys.argv:
 (home/'saved').write_text(sys.argv[sys.argv.index('-s')+1])
""")
        tmux.chmod(0o700)
        for name in ("a.b", "a.b", "a-b"):
            self.hub("open", name, "shell")
        calls = [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]
        creates = [call for call in calls if "new-session" in call]
        self.assertEqual(len(creates), 2)
        self.assertEqual(len([call for call in calls if "attach-session" in call]), 3)
        self.assertFalse(any("send-keys" in call or "-N" not in call for call in calls))
        self.assertNotEqual(creates[0][creates[0].index("-s")+1],
                            creates[1][creates[1].index("-s")+1])
        self.assertIn(str(self.root / "a.b"), creates[0])

    def test_private_project_account_choice_and_no_cli_secrets(self):
        self.repo("exercises")
        self.hub("conta", "exercises", "2")
        self.assertIn("Conta 2", self.hub("conta", "exercises").stdout)
        self.assertEqual((self.home / ".config/r8q/accounts.json").stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.root / "exercises" / "accounts.json").exists())
        self.hub("conta", "exercises", "1")
        self.assertIn("Conta 1", self.hub("conta", "exercises").stdout)
        for args in (("conta", "../exercises", "2"), ("conta", "exercises", "3"),
                     ("supabase", "2"), ("supabase", "secret")):
            self.assertNotEqual(self.hub(*args, check=False).returncode, 0)

    def test_menu_distinguishes_a_default_from_a_saved_provider(self):
        self.repo("hello")
        output = self.hub(answer="1\ns\n2\n0\n0\n").stdout
        self.assertIn("Supabase · Padrão (1)", output)
        self.assertIn("Supabase · Conta 2", output)
        self.assertIn("Sessões abertas mantêm a conta anterior.", output)
        self.assertIn("Conta 2", self.hub("conta", "hello").stdout)

    def test_account_selection_rejects_linked_storage(self):
        self.repo("hello")
        config = self.home / ".config/r8q/accounts.json"
        config.parent.mkdir(parents=True)
        other = self.home / "other"
        other.write_text('{"hello":"2"}')
        config.symlink_to(other)
        self.assertNotEqual(self.hub("conta", "hello", check=False).returncode, 0)
        self.assertNotEqual(self.hub("conta", "hello", "1", check=False).returncode, 0)
        self.assertTrue(config.is_symlink())

    def test_project_shell_selects_its_own_cli_home_and_python_environment(self):
        path = self.repo("lesson")
        venv = path / ".venv"
        (venv / "bin").mkdir(parents=True)
        (venv / "bin/python").touch()
        shell = self.home / "bash"
        shell.write_text(f"""#!{sys.executable}
import json,os
print(json.dumps([os.getcwd(), os.getenv("SUPABASE_HOME"), os.getenv("SUPABASE_NO_KEYRING"),
                  "SUPABASE_ACCESS_TOKEN" in os.environ, os.getenv("VIRTUAL_ENV"),
                  os.environ["PATH"].split(os.pathsep)[0]]))
""")
        shell.chmod(0o700)
        for number, dirname in (("1", ".supabase"), ("2", ".supabase-2")):
            self.hub("conta", "lesson", number)
            result = self.hub("_run", "lesson", "shell")
            self.assertEqual(json.loads(result.stdout), [
                str(path), str(self.home / dirname), "1", False, str(venv), str(venv / "bin")])
            self.assertEqual((self.home / dirname).stat().st_mode & 0o777, 0o700)

    def test_pin_must_be_read_in_a_terminal(self):
        self.assertNotEqual(self.hub("pin", answer="123456\n123456\n", check=False).returncode, 0)
        self.assertFalse((self.home / ".config/r8q/pin").exists())


class WorkstationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.config = self.home / "config"
        self.config.touch(mode=0o600)
        fake = self.home / "ssh"
        fake.write_text(f"""#!{sys.executable}
import json, pathlib, sys
(pathlib.Path.home() / "sent").write_text(json.dumps(sys.argv[1:]))
""")
        fake.chmod(0o700)
        self.sent = self.home / "sent"

    def run_tool(self, name, *args):
        return subprocess.run([TOOLS / name, *args], capture_output=True, timeout=10,
                              stdin=subprocess.DEVNULL, cwd=HUB.parents[2],
                              env={"HOME": str(self.home), "R8Q_SSH_CONFIG": str(self.config),
                                   "PATH": str(self.home) + os.pathsep + os.defpath})

    def test_private_config_is_required_before_opening_ssh(self):
        self.config.chmod(0o644)
        for mode in ("--install", "--check", "--unknown"):
            self.assertNotEqual(self.run_tool("phone-console", mode, self.config).returncode, 0)
        self.assertNotEqual(self.run_tool("phone-hub", "list").returncode, 0)
        self.assertFalse(self.sent.exists())

    def test_workstation_shortcut_only_accepts_fixed_commands(self):
        self.assertNotEqual(self.run_tool("phone-hub", "list; id").returncode, 0)
        self.assertFalse(self.sent.exists())
        self.assertEqual(self.run_tool("phone-hub", "list").returncode, 0)
        args = json.loads(self.sent.read_text())
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertIn("ForwardAgent=no", args)
        self.assertEqual(args[-3:], ["operator@r8q-debian", "hub", "list"])
