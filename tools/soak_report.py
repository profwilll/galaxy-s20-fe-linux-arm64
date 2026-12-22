#!/usr/bin/env python3
"""Extract a small allowlist of measurements from a single private ARM64 server test log."""
import argparse
import json
from pathlib import Path
import re
import sys

AUTH = "SSH verified with pinned host key. Invalid key and root denied."
ACTIVE = "Active services, TUN, unauthenticated Tailscale and restart verified."
HISTORY = "Previous boot journal, repository and job state persisted."
DONE = "R8Q_VM_ACCEPTED"
LOCAL_TESTS = ["Codex sandbox denied a write to the test workspace.", "R8Q_GH_CONFIG_OK",
               "R8Q_VERCEL_PREF_OK", "R8Q_SUPABASE_PROJECT_OK", "R8Q_AI_MEMORY_OK"]
FIELDS = {"peak_kib", "peak_tasks", "cpu_us", "throttled_us", "high_events", "max_events"}


def require(condition):
    if not condition:
        raise ValueError("Expected a single complete run with continuous progress")


def report(text):
    lines = text.splitlines()
    require(lines and lines[-1] == DONE and lines.count(DONE) == lines.count("R8Q_SEED_OK") == 1)
    clients = "R8Q_CODEX_TOOL_OK" in lines
    metrics = any(line.startswith("Agent cgroup ") for line in lines)
    require(clients or not metrics)
    boots, jobs, memory, agents, usage, times = {}, [], [], [], [], []
    events = []
    for line in lines:
        if line in (AUTH, ACTIVE, HISTORY, "R8Q_SEED_OK", "R8Q_CODEX_TOOL_OK", *LOCAL_TESTS):
            events.append(line)
        elif match := re.fullmatch(r"(first|reboot|cold) SSH ready after (\d+\.\d)s", line):
            events.append(match[1])
            boots[match[1]] = float(match[2])
        elif match := re.fullmatch(r"Supervised agent completions (\d+)", line):
            events.append("agent")
            agents.append(int(match[1]))
        elif line.startswith("Agent cgroup "):
            events.append("metrics")
            row = json.loads(line.removeprefix("Agent cgroup "))
            require(isinstance(row, dict) and set(row) == FIELDS)
            require(all(type(value) is int and value >= 0 for value in row.values()))
            usage.append(row)
        elif match := re.fullmatch(r"Job checkpoint (\d+), free estimate (\d+) KiB", line):
            events.append("job")
            jobs.append(int(match[1]))
            memory.append(int(match[2]))
        elif match := re.fullmatch(r"Observed (\d+) intervals over (\d+\.\d)s", line):
            events.append("duration")
            times.append((int(match[1]), float(match[2])))
    require(len(times) == 1)
    minutes, duration = times[0]
    require(1 <= minutes <= 1440 and minutes * 60 <= duration < (minutes + 1) * 60)
    point = (["agent"] if clients else []) + (["metrics"] if metrics else []) + ["job"]
    expected = ["R8Q_SEED_OK", "first", AUTH, ACTIVE, *point]
    if clients:
        expected.append("R8Q_CODEX_TOOL_OK")
        if metrics:
            expected.extend(LOCAL_TESTS)
    expected += ["reboot", ACTIVE, *point, HISTORY, "cold", ACTIVE, *point, HISTORY]
    require(events == expected + point * minutes + ["duration"])
    require(all(b > a for a, b in zip([0] + jobs, jobs)) and min(memory) > 0)
    cold = {"observations": minutes + 1, "duration_s": duration,
            "canary_advance": jobs[-1] - jobs[2], "min_available_kib": min(memory[2:]),
            "max_available_kib": max(memory[2:])}
    result = {"ssh_ready_s": boots, "initial_checkpoints": jobs[:3], "last_checkpoint": jobs[-1],
              "cold": cold}
    if clients:
        require(0 < agents[0] < agents[1] < agents[2])
        require(all(b >= a for a, b in zip(agents, agents[1:])))
        cold["agent_advance"] = agents[-1] - agents[2]
        require(cold["agent_advance"] >= minutes // 11)
        result["initial_agent_counts"] = agents[:3]
        result["last_agent_count"] = agents[-1]
    if metrics:
        require(all(row["peak_kib"] and row["peak_tasks"] and row["cpu_us"] for row in usage))
        for name in FIELDS:
            values = [row[name] for row in usage[2:]]
            require(values == sorted(values))
        cold["agent_peak_kib"] = usage[-1]["peak_kib"]
        cold["agent_peak_tasks"] = usage[-1]["peak_tasks"]
        for name in ("cpu_us", "throttled_us", "high_events", "max_events"):
            cold["agent_delta_" + name] = usage[-1][name] - usage[2][name]
        result["local_client_checks"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        require(not args.log.is_symlink() and args.log.is_file() and args.log.stat().st_size <= 8 << 20)
        result = report(args.log.read_text(errors="replace"))
    except (OSError, ValueError, RecursionError):
        print("No summary. Check for missing, partial or inconsistent test output.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
