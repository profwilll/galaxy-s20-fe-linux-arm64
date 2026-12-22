"""A durable agent checkpoint must follow a verified tool call."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

GUEST = Path(__file__).resolve().parents[1] / "lab/guest"


class AgentJobTest(unittest.TestCase):
    def test_only_a_completed_tool_loop_advances_the_counter(self):
        job = runpy.run_path(str(GUEST / "agent-job"))
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run") as run:
            path = Path(tmp) / "completed"
            for code, out in [(1, "R8Q_CODEX_TOOL_OK"), (0, ""), (0, "only started")]:
                run.return_value = subprocess.CompletedProcess([], code, out, "private stderr")
                with self.assertRaisesRegex(RuntimeError, "tool loop"):
                    job["run_once"](path)
                self.assertFalse(path.exists())
            run.return_value = subprocess.CompletedProcess([], 0, "R8Q_CODEX_TOOL_OK\n", "")
            self.assertEqual(job["run_once"](path), 1)
            self.assertEqual(job["run_once"](path), 2)
            self.assertEqual(path.read_text(), "2\n")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_job_result_must_be_fresh_and_consistent(self):
        state = runpy.run_path(str(GUEST / "check-state"))
        check = state["agent_status"]
        self.assertEqual(check("R8Q_AGENT_OK runs=2 uptime=8\nR8Q_AGENT_OK runs=3 uptime=325", 330), 3)
        for sample in ("", "R8Q_AGENT_OK runs=3 uptime=400",
                       "R8Q_AGENT_OK runs=2 uptime=8\nR8Q_AGENT_OK runs=2 uptime=9",
                       "R8Q_AGENT_OK runs=2 uptime=8\nR8Q_AGENT_OK runs=4 uptime=25"):
            with self.subTest(sample=sample), self.assertRaises(SystemExit):
                check(sample, 330)
        with self.assertRaises(SystemExit):
            check("R8Q_AGENT_OK runs=9 uptime=8", 1000)
