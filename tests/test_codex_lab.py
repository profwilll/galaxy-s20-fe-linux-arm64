"""Prove the local stand-in only rewards a real result for the issued call."""
from pathlib import Path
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
                                              "output": "read " + self.lab.challenge}]})
        self.assertEqual(completed["content"][0]["text"], "R8Q_OFFLINE_OK")
        self.assertTrue(self.lab.verified)

    def test_wrong_tool_or_content_cannot_satisfy_the_test(self):
        call = self.lab.reply(self.start)
        for identity, value in [("unrelated", self.lab.challenge), (call["call_id"], "no file")]:
            with self.assertRaises(ValueError):
                self.lab.reply({"input": [{"type": "function_call_output",
                                          "call_id": identity, "output": value}]})
        self.assertFalse(self.lab.verified)
