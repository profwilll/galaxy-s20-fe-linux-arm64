#!/usr/bin/env python3
"""Run a temporary unprivileged ARM64 test over USB. No Android installation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from phone import adb, probe, transport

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
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    temp = adb(*target, "shell", "mktemp -d /data/local/tmp/r8q-health.XXXXXXXX").decode().strip()
    if not re.fullmatch(r"/data/local/tmp/r8q-health\.[a-zA-Z0-9]{8}", temp):
        raise RuntimeError("Unexpected temporary directory. Inspect /data/local/tmp locally.")
    remote = temp + "/health"
    try:
        adb(*target, "push", str(binary), remote)
        if adb(*target, "shell", "sha256sum", remote).split()[:1] != [digest.encode()]:
            raise RuntimeError("Uploaded file hash differs. Refusing execution.")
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
            row["wifi_associated"] = adb(
                *target, "shell", "cmd wifi status | grep -c '^Wifi is connected' || true"
            ).strip() == b"1"
            print(json.dumps(row, sort_keys=True), flush=True)
    finally:
        try:
            adb(*target, "shell", f"rm -f {remote} && rmdir {temp} && test ! -e {temp}")
        except RuntimeError as error:
            raise RuntimeError(f"Cleanup unconfirmed. Inspect {temp} locally.") from error
        print("Temporary phone directory removed.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (RuntimeError, subprocess.CalledProcessError, OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
