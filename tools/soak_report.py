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
BOARD = "Board lab build verified over SSH: "
LOCAL_TESTS = ["Codex sandbox denied a write to the test workspace.", "R8Q_GH_CONFIG_OK",
               "R8Q_VERCEL_PREF_OK", "R8Q_SUPABASE_PROJECT_OK", "R8Q_AI_MEMORY_OK"]
TIMING_FIELDS = {"samples", "age_s", "max_gap_s", "ram_us", "agent_ms"}
FIELDS = {"peak_kib", "peak_tasks", "cpu_us", "throttled_us", "high_events", "max_events"}


def require(condition):
    if not condition:
        raise ValueError("Expected a single complete run with continuous progress")


def counters(payload, fields):
    row = json.loads(payload)
    require(isinstance(row, dict) and set(row) == fields)
    require(all(type(value) is int and value >= 0 for value in row.values()))
    return row


def distribution(measurements):
    # The nearest-rank rule is also meaningful when only one task completed.
    ordered = sorted(measurements)
    count = len(ordered)
    return {"count": count, "p50": ordered[(count - 1) // 2],
            "p95": ordered[(95 * count - 1) // 100], "max": ordered[-1]}


def timer_report(observations, agents):
    period = observations[2:]
    require(all(a["samples"] <= b["samples"] and a["max_gap_s"] <= b["max_gap_s"]
                for a, b in zip(period, period[1:])))
    result = {"timer_advance": period[-1]["samples"] - period[0]["samples"],
              "max_timer_gap_s": period[-1]["max_gap_s"],
              "max_sample_age_s": max(row["age_s"] for row in period),
              "ram_us": distribution(row["ram_us"] for row in period)}
    if agents:
        completed = []
        for index, (before, after) in enumerate(zip(agents[2:], agents[3:]), 1):
            require(after - before in (0, 1))
            if after > before:
                completed.append(period[index]["agent_ms"])
            else:
                require(period[index]["agent_ms"] == period[index - 1]["agent_ms"])
        if completed:
            result["agent_ms"] = distribution(completed)
    return result


def hourly_report(observations, agents, jobs, memory, usage):
    # Index 2 is the baseline after the cold boot. A block ending at minute
    # 60 counts intervals (0, 60], so adjacent blocks never share a sample.
    rows = []
    for start in range(2, len(jobs) - 1, 60):
        end = min(start + 60, len(jobs) - 1)
        current = observations[start + 1:end + 1]
        times = [observations[i]["agent_ms"] for i in range(start + 1, end + 1)
                 if agents[i] > agents[i - 1]]
        rows.append({
            "minutes": end - start, "end_minute": end - 2,
            "canary_advance": jobs[end] - jobs[start],
            "agent_advance": agents[end] - agents[start],
            "timer_advance": observations[end]["samples"] - observations[start]["samples"],
            "min_available_kib": min(memory[start + 1:end + 1]),
            "max_age_s": max(obs["age_s"] for obs in current),
            "agent_delta_cpu_us": usage[end]["cpu_us"] - usage[start]["cpu_us"],
            "agent_delta_throttled_us": usage[end]["throttled_us"] - usage[start]["throttled_us"],
            "ram_us": distribution(obs["ram_us"] for obs in current),
            "agent_ms": distribution(times) if times else None,
        })
    return rows


def report(text, *, require_board=False, hourly=False):
    lines = text.splitlines()
    require(lines and lines[-1] == DONE and lines.count(DONE) == lines.count("R8Q_SEED_OK") == 1)
    clients = "R8Q_CODEX_TOOL_OK" in lines
    metrics = any(line.startswith("Agent cgroup ") for line in lines)
    require(clients or not metrics)
    boots, jobs, memory, agents, usage, times = {}, [], [], [], [], []
    events, observations, releases = [], [], []
    for line in lines:
        if line in (AUTH, ACTIVE, HISTORY, "R8Q_SEED_OK", "R8Q_CODEX_TOOL_OK", *LOCAL_TESTS):
            events.append(line)
        elif match := re.fullmatch(r"(first|reboot|cold) SSH ready after (\d+\.\d)s", line):
            events.append(match[1])
            boots[match[1]] = float(match[2])
        elif match := re.fullmatch(r"Supervised agent completions (\d+)", line):
            events.append("agent")
            agents.append(int(match[1]))
        elif line.startswith(BOARD):
            release = line.removeprefix(BOARD)
            require(re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,3}\.[0-9]{1,3}-r8q-board-lab", release))
            releases.append(release)
            events.append("board")
        elif line.startswith("Agent cgroup "):
            events.append("metrics")
            usage.append(counters(line.removeprefix("Agent cgroup "), FIELDS))
        elif line.startswith("Observation "):
            events.append("timing")
            row = counters(line.removeprefix("Observation "), TIMING_FIELDS)
            require(0 < row["samples"] and row["age_s"] <= 100 and row["max_gap_s"] <= 100)
            require(row["ram_us"] > 0 and bool(row["agent_ms"]) == clients)
            observations.append(row)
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
    point = (["agent"] if clients else []) + (["metrics"] if metrics else [])
    point += (["timing"] if observations else []) + ["job"]
    require(not require_board or (releases and observations and (not clients or metrics)))
    require(not releases or (len(releases) == 3 and len(set(releases)) == 1))
    identity = ["board"] if releases else []
    expected = ["R8Q_SEED_OK", "first", *identity, AUTH, ACTIVE, *point]
    if clients:
        expected.append("R8Q_CODEX_TOOL_OK")
        if metrics:
            expected.extend(LOCAL_TESTS)
    expected += ["reboot", *identity, ACTIVE, *point, HISTORY, "cold", *identity, ACTIVE, *point, HISTORY]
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
    if releases:
        result["board_release"] = releases[0]
    if observations:
        cold.update(timer_report(observations, agents))
        # Allow for the position of the first and last observations between samples.
        require((cold["timer_advance"] + 1) * 100 >= minutes * 60)
    if hourly:
        require(observations and clients and metrics)
        result["hourly"] = hourly_report(observations, agents, jobs, memory, usage)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--hourly", action="store_true",
                        help="group full client telemetry by nominal hours since cold startup")
    parser.add_argument("--require-board", action="store_true",
                        help="require three matching board releases and full telemetry")
    args = parser.parse_args()
    try:
        require(not args.log.is_symlink() and args.log.is_file() and args.log.stat().st_size <= 8 << 20)
        result = report(args.log.read_text(errors="replace"), require_board=args.require_board,
                        hourly=args.hourly)
    except (OSError, ValueError, RecursionError):
        print("No summary. Check for missing, partial or inconsistent test output.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
