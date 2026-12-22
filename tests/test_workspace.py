"""A disposable client can only publish a verified edit once."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

GUEST = Path(__file__).resolve().parents[1] / "lab/guest"


def reply(request, output):
    return {"input": [{"type": "function_call_output", "call_id": request["call_id"], "output": output}],
            "tools": [{"name": "exec_command"}]}


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.codex = runpy.run_path(str(GUEST / "codex-offline"))
        self.job = runpy.run_path(str(GUEST / "agent-job"))
        self.module = runpy.run_path(str(GUEST / "workspace"))
        self.start = {"input": [], "tools": [{"name": "exec_command"}]}

    def test_protocol_requires_both_real_results_in_order(self):
        lab = self.module["Edit"](self.codex)
        read = lab.reply(self.start)
        self.assertNotIn(lab.nonce, read["arguments"])
        with self.assertRaises(ValueError):
            lab.reply(reply(read, "R8Q_GREEN " + lab.nonce))
        edit = lab.reply(reply(read, "R8Q_RED " + lab.nonce))
        self.assertNotEqual(read["call_id"], edit["call_id"])
        self.assertNotIn(lab.nonce, edit["arguments"])
        for item in [reply(read, "R8Q_GREEN " + lab.nonce), reply(edit, "R8Q_GREEN"),
                     reply(edit, "R8Q_RED " + lab.nonce), reply(edit, "R8Q_GREEN wrong")]:
            with self.assertRaises(ValueError):
                lab.reply(item)
        self.assertFalse(lab.verified)
        message = lab.reply(reply(edit, "R8Q_GREEN " + lab.nonce))
        self.assertEqual(message["content"][0]["text"], "R8Q_OFFLINE_OK")
        self.assertTrue(lab.verified)

    def test_workspace_mode_has_no_credentials_or_extra_write_roots(self):
        with tempfile.TemporaryDirectory() as directory, patch("subprocess.run") as run:
            for mode in ("workspace-write", "read-only"):
                home = Path(directory) / mode
                (home / "test").mkdir(parents=True)
                self.codex["invoke"](home, 4321, mode, "Synthetic check")
                args, kwargs = run.call_args
                argv = args[0]
                self.assertEqual(argv[argv.index("--sandbox")+1], mode)
                self.assertFalse(any("KEY" in k or "TOKEN" in k for k in kwargs["env"]))
                settings = (home / ".codex/config.toml").read_text()
                self.assertIn(f'sandbox_mode = "{mode}"', settings)
                self.assertIn("requires_openai_auth = false", settings)
                if mode == "workspace-write":
                    for flag in ("network_access = false", "exclude_slash_tmp = true",
                                 "exclude_tmpdir_env_var = true"):
                        self.assertIn(flag, settings)
            with self.assertRaises(ValueError):
                self.codex["invoke"](Path(directory), 4321, "unknown", "Unexpected")

    def sample(self, home, fixture, _mode, _prompt):
        # Run the *two fixed synthetic commands* in a throwaway working tree.
        request = fixture.reply(self.start)
        statuses = []
        while request["type"] == "function_call":
            command = json.loads(request["arguments"])["cmd"]
            proc = subprocess.run(["/bin/sh", "-c", command], cwd=home / "test",
                                  stdin=subprocess.DEVNULL, capture_output=True,
                                  env={"PATH": "/usr/bin:/bin", "HOME": str(home)}, text=True, timeout=10)
            statuses.append(proc.returncode)
            request = fixture.reply(reply(request, proc.stdout))
        self.assertEqual(statuses, [1, 0])
        self.assertTrue(fixture.verified)

    def test_verified_task_restarts_after_commit_and_survives_another_launch(self):
        attempt = self.module["attempt"]
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            run = Mock(side_effect=self.sample)
            first = attempt(state, self.codex, self.job, run)
            self.assertEqual(first[0], "R8Q_WORKSPACE_COMMITTED")
            self.assertFalse((state / "completed").exists())
            recovered = attempt(state, self.codex, self.job, run)
            self.assertEqual(recovered, ("R8Q_WORKSPACE_RECOVERED", first[1]))
            self.assertEqual((state / "completed").read_text(), "1\n")
            self.assertEqual(attempt(state, self.codex, self.job, run), ("R8Q_WORKSPACE_PERSISTED", first[1]))
            run.assert_called_once()
            self.assertEqual(run.call_args.args[2], "workspace-write")
            (state / "project/task.py").write_text("unexpected output")
            with self.assertRaises(ValueError):
                attempt(state, self.codex, self.job, run)
            run.assert_called_once()

    def test_no_publication_after_invalid_edit_or_lost_project(self):
        def corrupted(home, fixture, mode, prompt):
            self.sample(home, fixture, mode, prompt)
            (home / "test/task.py").write_text("unexpected change")

        attempt = self.module["attempt"]
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            with self.assertRaises(ValueError):
                attempt(state, self.codex, self.job, corrupted)
            self.assertEqual(list(state.iterdir()), [])
            (state / "completed").write_text("1\n")
            with self.assertRaises(ValueError):
                attempt(state, self.codex, self.job, self.sample)

    def test_journal_must_tie_both_boots_to_the_same_git_revision(self):
        validate = self.module["validate"]
        rev = "a" * 40
        first = [("17", "CLIENT", ""), ("17", "COMMITTED", rev), ("1", "EXIT", ""),
                 ("19", "RECOVERED", rev)]
        cold = [("17", "PERSISTED", rev)]
        validate(first, "19")
        validate(cold, "17", previous=first)
        for row in first:
            incomplete = [r for r in first if r != row]
            with self.assertRaises(ValueError):
                validate(incomplete, "19")
        for wrong in ([first[0], *first], first + [first[-1]], first[:-1] + [("17", "RECOVERED", rev)],
                      first[:-1] + [("19", "RECOVERED", "b" * 40)]):
            with self.assertRaises(ValueError):
                validate(wrong, "19")
        for wrong in ([], cold * 2, [("17", "PERSISTED", "b" * 40)], [("18", "PERSISTED", rev)]):
            with self.assertRaises(ValueError):
                validate(wrong, "17", previous=first)

    def test_only_loopback_can_be_up_and_sit_must_have_no_address(self):
        isolated = self.module["isolated"]
        lo = {"ifname": "lo", "link_type": "loopback", "flags": ["UP", "LOOPBACK", "LOWER_UP"],
              "addr_info": [{"local": "127.0.0.1"}, {"local": "::1"}]}
        sit = {"ifname": "sit0", "link_type": "sit", "flags": ["NOARP"], "operstate": "DOWN",
               "addr_info": []}
        self.assertEqual(isolated([lo]), "LOOPBACK")
        self.assertEqual(isolated([sit, lo]), "SIT_DOWN")
        for wrong in ([], [sit], [lo, lo], [lo, dict(sit, ifname="eth0")],
                      [lo, dict(sit, flags=["UP"])], [lo, dict(sit, operstate="UNKNOWN")],
                      [lo, dict(sit, addr_info=[{"local": "::1"}])], [lo, dict(sit, link_type="other")],
                      [dict(lo, addr_info=[])], [dict(lo, flags=["LOOPBACK"])],
                      [dict(lo, addr_info=[{"local": "127.0.0.1"}, {"local": "192.0.2.3"}])]):
            with self.assertRaises(ValueError):
                isolated(wrong)

    def test_journal_accepts_only_the_expected_manager_exit_and_worker_markers(self):
        rev = "b" * 40
        rows = [{"_PID": "1", "MESSAGE": "Starting worker"},
                {"_PID": "55", "MESSAGE": "R8Q_NET_SIT_DOWN"},
                {"_PID": "55", "MESSAGE": "R8Q_WORKSPACE_CLIENT"},
                {"_PID": "55", "MESSAGE": "R8Q_WORKSPACE_COMMITTED " + rev},
                {"_PID": "1", "MESSAGE": "worker ended", "EXIT_STATUS": "75"},
                {"_PID": "1", "MESSAGE": "Restarting service"},
                {"_PID": "59", "MESSAGE": "R8Q_WORKSPACE_RECOVERED " + rev}]

        def parsed():
            with patch("subprocess.check_output", return_value="\n".join(map(json.dumps, rows))):
                return self.module["events"]("0")

        self.module["validate"](parsed(), "59")
        rows[4] = {"_PID": "1", "MESSAGE": "Main process exited, code=exited, status=75/TEMPFAIL"}
        self.module["validate"](parsed(), "59")
        rows[4]["_PID"] = "55"
        with self.assertRaises(ValueError):
            self.module["validate"](parsed(), "59")
