#!/usr/bin/env python3
"""Measure a native handset with independent, pinned SSH logins from a workstation."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time


PROBE = """set -eu
test "$(findmnt -n -o SOURCE /)" = /dev/sda36
grep -Eq '(^| )r8q[.]target=G780GXXS3CVJ1( |$)' /proc/cmdline
cat /proc/sys/kernel/random/boot_id
systemctl is-system-running || :
systemctl is-active --quiet r8q-radio
test "$(cat /sys/class/net/wlan0/operstate)" = up
systemctl show -p NRestarts --value r8q-radio
systemctl is-active --quiet r8q-power
systemctl is-active --quiet r8q-health.timer
systemctl is-active --quiet tailscaled
cat /sys/class/power_supply/battery/health
cat /sys/class/power_supply/battery/status
/usr/local/bin/r8q-health"""
METRICS = ("uptime_s", "online_cpus", "mem_available_kib", "soc_max_milli_c",
           "battery_deci_c", "battery_pct", "battery_uv", "usb_online")
CHARGE = ("Full", "Charging", "Not charging", "Discharging", "Unknown")
FLAGS = ("running", "healthy", "same_boot")
MAX_MINUTES = 60


def command(config):
    info = config.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError("Require a private SSH config.")
    return ["ssh", "-T", "-F", str(config.resolve()), "-oBatchMode=yes",
            "-oControlMaster=no", "-oControlPath=none", "-oStrictHostKeyChecking=yes",
            "-oForwardAgent=no", "-oClearAllForwardings=yes", "-oConnectTimeout=12",
            "operator@r8q-debian", PROBE]


def decode(output, baseline):
    boot, state, restarts, health, charge, payload = output.splitlines()
    if (not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot)
            or not re.fullmatch(r"[0-9]{1,10}", restarts)):
        raise ValueError("Invalid system state.")
    data = json.loads(payload)
    if (not isinstance(data, dict) or data.get("arch") != "aarch64"
            or not all(type(data.get(key)) is int for key in METRICS)):
        raise ValueError("Invalid health reading.")
    fields = {key: data[key] for key in METRICS}
    return baseline or boot, dict(connection=True, same_boot=baseline in (None, boot),
                                  running=state == "running", radio_restarts=int(restarts),
                                  healthy=health == "Good",
                                  charge=charge if charge in CHARGE else "Unknown", **fields)


def review(row):
    """Experiment cutoffs, independent of the kernel's thermal control."""
    return row.get("connection") and (not row["healthy"] or row["battery_deci_c"] >= 420
                                      or row["soc_max_milli_c"] >= 82000)


def observe(argv, minutes):
    baseline = None
    started = time.monotonic()
    for i in range(minutes + 1):
        time.sleep(max(0, started + i * 60 - time.monotonic()))
        row = dict(sample=i, elapsed_s=round(time.monotonic() - started, 3), connection=False)
        try:
            output = subprocess.check_output(argv, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             timeout=24, text=True)
            baseline, reading = decode(output, baseline)
            row.update(reading)
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
            pass  # Keep the missing sample, discard private command output.
        yield row
        if review(row):
            break


def summarize(rows, minutes):
    """Do not forward any text from private measurements to the report."""
    if not rows or len(rows) > MAX_MINUTES + 1:
        raise ValueError("Invalid measurement count.")
    good, times = [], []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or type(row.get("sample")) is not int or row["sample"] != i:
            raise ValueError("Missing observation.")
        elapsed = row.get("elapsed_s")
        if (type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0
                or (times and elapsed <= times[-1]) or type(row.get("connection")) is not bool):
            raise ValueError("Invalid sample.")
        times.append(elapsed)
        if not row["connection"]:
            continue
        if (not all(type(row.get(key)) is int for key in (*METRICS, "radio_restarts"))
                or not all(type(row.get(key)) is bool for key in FLAGS)
                or row.get("charge") not in CHARGE):
            raise ValueError("Invalid measurement.")
        good.append(row)
    gaps = [round(b - a, 3) for a, b in zip(times, times[1:])]
    continuous = (len(good) == len(rows) == minutes + 1
                  and all(abs(t - 60 * i) <= 2 for i, t in enumerate(times))
                  and all(r["running"] and r["same_boot"] and not review(r) for r in good)
                  and all(b["uptime_s"] > a["uptime_s"] and b["radio_restarts"] == a["radio_restarts"]
                          for a, b in zip(good, good[1:])))
    result = dict(attempts=len(rows), successful=len(good), elapsed_s=round(times[-1] - times[0], 3),
                  longest_gap_s=max(gaps, default=None), all_checks_passed=continuous)
    if good:
        for key in (*METRICS, "radio_restarts"):
            values = [r[key] for r in good]
            result[key] = [min(values), max(values)]
        result["charge"] = [item for item in CHARGE if any(r["charge"] == item for r in good)]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ssh-config", type=Path, help="mode 0600, with a pinned r8q-debian host")
    mode.add_argument("--report", action="store_true", help="read private JSON lines from stdin")
    parser.add_argument("--minutes", type=int, default=0, help="0 for a single check, up to 60")
    args = parser.parse_args()
    if not 0 <= args.minutes <= MAX_MINUTES:
        parser.error("duration outside 0 to 60 minutes")
    rows = []
    try:
        if args.report:
            for line in sys.stdin:
                if len(rows) > MAX_MINUTES or len(line) > 2048:
                    raise ValueError("Excessive input.")
                rows.append(json.loads(line))
        else:
            for reading in observe(command(args.ssh_config), args.minutes):
                print(json.dumps(reading, sort_keys=True), flush=True)
                rows.append(reading)
        result = summarize(rows, args.minutes)
    except (ValueError, OSError, RecursionError, OverflowError):
        sys.exit("Check the private configuration or measurement format.")
    if args.report:
        print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["all_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
