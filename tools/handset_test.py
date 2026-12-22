#!/usr/bin/env python3
"""Run a temporary unprivileged ARM64 test over USB. No Android installation."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from phone import adb, probe, transport
from device_temp import stage

ROOT = Path(__file__).resolve().parents[1]


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--interval", type=int, default=60, help="seconds between samples")
    opts = parser.parse_args()
    if not 1 <= opts.samples <= 1440 or not 5 <= opts.interval <= 3600:
        parser.error("use 1–1440 samples and an interval of 5–3600 seconds")
    target = transport()
    if not probe(target)["target_candidate"]:
        print("Target identity incomplete or inconsistent. Stopping before upload.", file=sys.stderr)
        return 2
    subprocess.run([ROOT / "tools/builder", "tools/health"], stdout=sys.stderr, check=True)
    binary = ROOT / ".local/work/r8q-health"
    with stage(target, binary, "health") as (_, remote):
        adb(*target, "shell", "chmod", "700", remote)
        start = time.monotonic()
        for i in range(opts.samples):
            if i:
                time.sleep(max(0, start + opts.interval * i - time.monotonic()))
            row = json.loads(adb(*target, "shell", remote, "--check"))
            if row["arch"] != "aarch64" or row["verified_bytes"] != 4194304:
                raise RuntimeError("ARM64 memory check failed")
            row["sample"] = i + 1
            row["host_elapsed_s"] = round(time.monotonic() - start, 3)
            status = adb(
                *target, "shell", "cmd wifi status 2>/dev/null | awk "
                "'/^Wifi is connected/ {print 1} /^Wifi is (not connected|disabled)/ {print 0}'"
            ).strip()
            row["wifi_associated"] = {b"1": True, b"0": False}.get(status)
            print(json.dumps(row, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (RuntimeError, subprocess.CalledProcessError, OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
