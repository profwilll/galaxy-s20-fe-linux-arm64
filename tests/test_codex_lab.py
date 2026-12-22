"""Prove the local stand-in only rewards a real result for the issued call."""
import json
from pathlib import Path
import subprocess
import tempfile
import runpy
import unittest

DEMO = Path(__file__).resolve().parents[1] / "lab/guest/codex-offline"


class OfflineTest(unittest.TestCase):
    def setUp(self):
        fixture = runpy.run_path(str(DEMO))["Fixture"]
        self.lab = fixture()
        self.start = {"tools": [{"type": "function", "name": "exec_command"}], "input": []}

    def test_two_turns_require_a_matching_tool_response(self):
        request = self.lab.reply(self.start)
        self.assertEqual(request["type"], "function_call")
        self.assertNotIn(self.lab.challenge, request["arguments"])
        completed = self.lab.reply({"input": [{"type": "function_call_output",
                                              "call_id": request["call_id"],
                                              "output": "R8Q_WRITE_DENIED " + self.lab.challenge}]})
        self.assertEqual(completed["content"][0]["text"], "R8Q_OFFLINE_OK")
        self.assertTrue(self.lab.verified)

    def test_plain_writable_shell_cannot_pass_the_fixture(self):
        request = self.lab.reply(self.start)
        cmd = json.loads(request["arguments"])["cmd"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "challenge.txt").write_text(self.lab.challenge)
            run = subprocess.run(["sh", "-c", cmd], cwd=path, capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertNotIn(self.lab.challenge, run.stdout)
            self.assertIn("R8Q_SANDBOX_WRITABLE", run.stdout)
            self.assertTrue((path / ".r8q-write-check").is_file())

    def test_a_read_alone_is_not_evidence_of_write_protection(self):
        call = self.lab.reply(self.start)
        with self.assertRaises(ValueError):
            self.lab.reply({"input": [{"type": "function_call_output",
                            "call_id": call["call_id"], "output": self.lab.challenge}]})
        self.assertFalse(self.lab.verified)

    def test_wrong_tool_or_content_cannot_satisfy_the_test(self):
        call = self.lab.reply(self.start)
        for identity, value in [("unrelated", self.lab.challenge), (call["call_id"], "no file")]:
            with self.assertRaises(ValueError):
                self.lab.reply({"input": [{"type": "function_call_output",
                                          "call_id": identity, "output": value}]})
        self.assertFalse(self.lab.verified)
