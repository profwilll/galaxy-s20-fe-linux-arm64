"""A durable agent checkpoint must follow a verified tool call."""
from contextlib import redirect_stdout
import io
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
                with redirect_stdout(io.StringIO()) as messages, self.assertRaisesRegex(RuntimeError, "tool loop"):
                    job["run_once"](path)
                self.assertEqual(messages.getvalue(), "R8Q_AGENT_ERROR unknown\n")
                self.assertFalse(path.exists())
            run.return_value = subprocess.CompletedProcess([], 0, "R8Q_CODEX_TOOL_OK\n", "")
            self.assertEqual(job["run_once"](path), 1)
            self.assertEqual(job["run_once"](path), 2)
            self.assertEqual(path.read_text(), "2\n")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_reject_a_damaged_or_redirected_counter_before_starting_a_tool(self):
        job = runpy.run_path(str(GUEST / "agent-job"))
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run") as run:
            counter = Path(tmp) / "completed"
            for data in (b"", b"\xff", b"0\n", b"-4\n", b"42", b"+8\n", b"6\n3\n", b"1" * 4096, b"private"):
                counter.write_bytes(data)
                with redirect_stdout(io.StringIO()) as out, self.assertRaisesRegex(RuntimeError, "checkpoint"):
                    job["run_once"](counter)
                self.assertEqual(out.getvalue(), "R8Q_AGENT_ERROR checkpoint\n")
                self.assertEqual(counter.read_bytes(), data)
            counter.write_bytes(b"5\n")
            link = Path(tmp) / "redirect"
            link.symlink_to(counter)
            with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "checkpoint"):
                job["run_once"](link)
            run.assert_not_called()

    def test_tool_launch_errors_only_publish_a_fixed_reason_and_preserve_progress(self):
        job = runpy.run_path(str(GUEST / "agent-job"))
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run") as run:
            counter = Path(tmp) / "completed"
            counter.write_bytes(b"6\n")
            for failure, label in [(subprocess.TimeoutExpired("private", 360, stderr=b"private"), "timeout"),
                                   (FileNotFoundError("private"), "missing"), (PermissionError("private"), "permission"),
                                   (OSError("private"), "launch")]:
                run.side_effect = failure
                with redirect_stdout(io.StringIO()) as out, self.assertRaises(RuntimeError) as raised:
                    job["run_once"](counter)
                self.assertEqual(out.getvalue(), f"R8Q_AGENT_ERROR {label}\n")
                self.assertNotIn("private", str(raised.exception))
                self.assertTrue(raised.exception.__suppress_context__)
                self.assertEqual(counter.read_bytes(), b"6\n")

    def test_failed_flush_preserves_the_old_count_and_retry_ignores_stale_link(self):
        job = runpy.run_path(str(GUEST / "agent-job"))
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run") as run:
            counter = Path(tmp) / "completed"
            counter.write_bytes(b"6\n")
            decoy = Path(tmp) / "other"
            decoy.write_text("unchanged")
            stale = counter.with_suffix(".tmp")
            stale.symlink_to(decoy)
            run.return_value = subprocess.CompletedProcess([], 0, "R8Q_CODEX_TOOL_OK\n", "")
            with patch("os.fsync", side_effect=OSError(28, "No space left on device")):
                with redirect_stdout(io.StringIO()) as out, self.assertRaisesRegex(RuntimeError, "checkpoint"):
                    job["run_once"](counter)
                self.assertEqual(out.getvalue(), "R8Q_AGENT_ERROR checkpoint\n")
            self.assertEqual(counter.read_bytes(), b"6\n")
            self.assertEqual(set(Path(tmp).iterdir()), {counter, decoy, stale})
            self.assertEqual(job["run_once"](counter), 7)
            self.assertEqual(counter.read_bytes(), b"7\n")
            self.assertTrue(stale.is_symlink())
            self.assertEqual(decoy.read_text(), "unchanged")
            self.assertEqual(run.call_count, 2)

    def test_classify_sandbox_failure_without_returning_cli_output(self):
        classify = runpy.run_path(str(GUEST / "agent-job"))["cause"]
        for data, expected in (("Read-only sandbox allowed a file", "writable"),
                               ("could not create the read-only sandbox", "isolation"),
                               ("private stderr", "unknown")):
            self.assertEqual(classify(data + " arbitrary tool output"), expected)

    def test_job_resource_limits_fail_on_oom_or_blocked_forks(self):
        resources = runpy.run_path(str(GUEST / "check-state"))["resource_status"]
        values = {"memory.max": str(1536 << 20), "memory.high": str(1024 << 20),
                  "cpu.max": "150000 100000", "pids.max": "192", "pids.peak": "11",
                  "cpu.stat": "usage_usec 123456\nnr_throttled 4\nthrottled_usec 123",
                  "memory.peak": str(42 << 20), "pids.events": "max 0",
                  "memory.events": "high 3\nmax 0\noom 0\noom_kill 0"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, content in values.items():
                (root / name).write_text(content + "\n")
            sample = resources(root)
            self.assertEqual(sample["peak_kib"], 42 * 1024)
            self.assertEqual(sample["peak_tasks"], 11)
            self.assertEqual(sample["cpu_us"], 123456)
            self.assertEqual(sample["high_events"], 3)
            for name, bad in (("memory.max", "max"), ("cpu.max", "120000 100000"),
                              ("pids.events", "max 1"),
                              ("memory.events", "high 0\nmax 2\noom 1\noom_kill 0"),
                              ("memory.events", "high 0\nmax 2\noom 0\noom_kill 1")):
                (root / name).write_text(bad)
                with self.subTest(name=name, value=bad), self.assertRaises(SystemExit):
                    resources(root)
                (root / name).write_text(values[name])

    def test_job_result_must_be_fresh_and_consistent(self):
        state = runpy.run_path(str(GUEST / "check-state"))
        check = state["agent_status"]
        first = "R8Q_AGENT_OK runs=2 uptime=8 elapsed_ms=7000"
        last = "R8Q_AGENT_OK runs=3 uptime=325 elapsed_ms=60500"
        self.assertEqual(check(first + "\n" + last, 330), (3, 60500))
        for sample in ("", last.replace("325", "400"), last.replace("60500", "0"),
                       first + "\n" + last.replace("runs=3", "runs=2"),
                       first + "\n" + last.replace("runs=3", "runs=4")):
            with self.subTest(sample=sample), self.assertRaises(SystemExit):
                check(sample, 330)
        with self.assertRaises(SystemExit):
            check(first, 1000)
