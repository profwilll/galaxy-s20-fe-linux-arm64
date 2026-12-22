import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import soak_report as soak


def sample(*, clients=True, telemetry=False, timed=False):
    lines = ["This line contains private information", "R8Q_SEED_OK"]
    for index, phase in enumerate(("first", "reboot", "cold", None), 1):
        if phase:
            lines.append(f"{phase} SSH ready after 2.0s")
            if index == 1:
                lines.append(soak.AUTH)
            lines.append(soak.ACTIVE)
        if clients:
            lines.append(f"Supervised agent completions {index}")
            if telemetry:
                lines.append('Agent cgroup {"peak_kib":8000,"peak_tasks":11,"cpu_us":5000,'
                             '"throttled_us":200,"high_events":0,"max_events":0}')
        if timed:
            lines.append('Observation ' + json.dumps(
                dict(samples=index, age_s=14, max_gap_s=61, ram_us=1000 * index,
                     agent_ms=index * 3000 if clients else 0)))
        lines.append(f"Job checkpoint {index}, free estimate {200-index} KiB")
        if clients and phase == "first":
            lines.append("R8Q_CODEX_TOOL_OK")
            if telemetry:
                lines.extend(soak.LOCAL_TESTS)
        if phase in ("reboot", "cold"):
            lines.append(soak.HISTORY)
    lines += ["Observed 1 intervals over 62.6s", "R8Q_VM_ACCEPTED"]
    return "\n".join(lines)


class SoakReport(unittest.TestCase):
    def test_count_cold_progress_only_and_drop_arbitrary_text(self):
        for clients in (True, False):
            result = soak.report(sample(clients=clients))
            self.assertNotIn("private", str(result))
            self.assertEqual(result["cold"]["observations"], 2)
            self.assertEqual(result["cold"]["canary_advance"], 1)
            self.assertEqual(result["cold"]["min_available_kib"], 196)
            self.assertEqual(result["cold"].get("agent_advance"), 1 if clients else None)

    def test_hourly_deltas_count_each_interval_once_and_preserve_a_partial_hour(self):
        prefix = sample(telemetry=True, timed=True).split("Supervised agent completions 4")[0]
        lines = []
        for minute in range(1, 63):
            # The final two minutes contain no new task. Their last result is carried forward.
            completed = 3 + min(minute, 60) // 5
            lines += [f"Supervised agent completions {completed}",
                      "Agent cgroup " + json.dumps(dict(peak_kib=8000, peak_tasks=11, cpu_us=5000+minute,
                                                       throttled_us=200+minute, high_events=0, max_events=0)),
                      "Observation " + json.dumps(dict(samples=minute+3, age_s=minute, max_gap_s=61,
                                                      ram_us=minute*1000, agent_ms=completed*3000)),
                      f"Job checkpoint {3+2*minute}, free estimate {500-minute} KiB"]
        log = prefix + "\n".join(lines + ["Observed 62 intervals over 3721.5s", soak.DONE])
        result = soak.report(log, hourly=True)
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("hourly", soak.report(log))
        first, last = result["hourly"]
        self.assertEqual((first["minutes"], last["minutes"]), (60, 2))
        self.assertEqual((first["end_minute"], last["end_minute"]), (60, 62))
        self.assertEqual(first["agent_ms"], {"count": 12, "p50": 27000, "p95": 45000, "max": 45000})
        self.assertIsNone(last["agent_ms"])
        self.assertEqual(first["ram_us"]["p95"], 57000)
        self.assertEqual(last["ram_us"]["count"], 2)
        self.assertEqual(first["min_available_kib"], 440)
        self.assertEqual(last["max_age_s"], 62)
        for field in ("agent_advance", "canary_advance", "timer_advance", "agent_delta_cpu_us",
                      "agent_delta_throttled_us"):
            self.assertEqual(first[field] + last[field], result["cold"][field])
        for bad in (log[:-12], sample(), sample(telemetry=True), sample(clients=False, timed=True)):
            with self.assertRaises(ValueError):
                soak.report(bad, hourly=True)

    def test_cgroup_summary_requires_every_observation(self):
        log = sample(telemetry=True)
        data = soak.report(log)
        self.assertEqual(data["cold"]["agent_peak_kib"], 8000)
        self.assertEqual(data["cold"]["agent_peak_tasks"], 11)
        self.assertTrue(data["local_client_checks"])
        for marker in ["Agent cgroup ", *soak.LOCAL_TESTS, '"peak_tasks":11']:
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                soak.report(log.replace(marker, "Missing ", 1))

    def test_window_timings_exclude_previous_boot_and_initial_agent_run(self):
        for clients in (False, True):
            text = sample(clients=clients, telemetry=clients, timed=True)
            cold = soak.report(text)["cold"]
            self.assertEqual(cold["timer_advance"], 1)
            self.assertEqual(cold["max_timer_gap_s"], 61)
            self.assertEqual(cold["ram_us"]["count"], 2)
            self.assertEqual(cold["ram_us"]["p95"], 4000)
            if clients:
                self.assertEqual(cold["agent_ms"]["count"], 1)
                self.assertEqual(cold["agent_ms"]["p50"], 12000)
            else:
                self.assertNotIn("agent_ms", cold)
            for item in (text.replace('Observation ', '', 1), text.replace('"age_s": 14', '"age_s": 101'),
                         text.replace('"samples": 4', '"samples": 1'),
                         text.replace('"max_gap_s": 61', '"max_gap_s": 115'),
                         text.replace('"ram_us": 4000', '"ram_us": -1')):
                with self.assertRaises(ValueError):
                    soak.report(item)

    def test_board_report_requires_three_consistent_identifications_and_timings(self):
        fixture = sample(telemetry=True, timed=True)
        release = "6.18.70-r8q-board-lab"
        marker = "Board lab build verified over SSH: " + release
        log = fixture.replace("after 2.0s", "after 2.0s\n" + marker)
        result = soak.report(log, require_board=True)
        self.assertEqual(result["board_release"], release)
        self.assertNotIn("board_release", soak.report(fixture))
        for wrong in (fixture, log.replace(marker, "", 1), log.replace("6.18.70", "6.18.71", 1),
                      log.replace("r8q-board-lab", "r8q-lab"), log.replace(release, "private text"),
                      "\n".join(x for x in log.splitlines() if not x.startswith("Observation "))):
            with self.assertRaises(ValueError):
                soak.report(wrong, require_board=True)

    def test_timer_counts_must_progress_during_longer_windows(self):
        log = sample(clients=False, timed=True)
        # Add a second interval where the reported timer history has frozen.
        first, final = log.split("Observed ")
        extra = first[first.rfind("Observation "):].replace("Job checkpoint 4", "Job checkpoint 5")
        final = final.replace("1 intervals over 62.6", "2 intervals over 122.6")
        soak.report(first + extra + "Observed " + final)
        frozen = (first + extra).replace('"samples": 4', '"samples": 3')
        with self.assertRaises(ValueError):
            soak.report(frozen + "Observed " + final)

    def test_partial_concatenated_or_stalled_runs_fail(self):
        log = sample()
        for bad in (log[:-10], log + "\n" + log, log.replace(" 62.6s", " 59.0s"),
                    log.replace(soak.AUTH, ""), log.replace(" 1 intervals", " 2 intervals"),
                    log.replace("Job checkpoint 4", "Job checkpoint 3"),
                    log.replace("cold SSH", "first SSH"),
                    log.replace("completions 3", "completions 2")):
            with self.subTest(sample=bad), self.assertRaises(ValueError):
                soak.report(bad)
