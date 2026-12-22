#!/usr/bin/env python3
"""Test Linux ARM64 tools under the stock kernel, without root, accounts or a daemon."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

from device_temp import stage
from phone import adb, probe, transport

ROOT = Path(__file__).resolve().parents[1]
STEPS = ["node", "python", "git", "gh", "ai-memory", "codex", "tailscale"]


def results(output, providers=False):
    required = ["vercel", "supabase", "copilot"] if providers else STEPS
    seen, versions = [], {}
    lines = output.decode(errors="replace").splitlines()
    for line in lines:
        if line.startswith("STEP=") and line[5:] in required:
            seen.append(line[5:])
            continue
        if not seen:
            continue
        # No phone identifiers, extra banners or build metadata.
        name = "sqlite" if line.startswith("SQLITE_OK ") else seen[-1]
        match = re.search(r"(?<![0-9.])([0-9]+\.[0-9]+\.[0-9]+)(?![0-9]|\.[0-9])", line)
        if match and name not in versions:
            versions[name] = match[1]
            print(name, match[1], flush=True)
    if (seen != required or (not providers and "WORKLOAD_OK" not in lines)
            or not lines or lines[-1] != "R8Q_RUNTIME_OK"):
        raise RuntimeError("Runtime failed at " + (seen[-1] if seen else "startup"))
    missing = (set(required) if providers else set(required) | {"sqlite"}) - versions.keys()
    if missing:
        raise RuntimeError("Missing version information: " + ", ".join(sorted(missing)))
    if not providers:
        print("WORKLOAD_OK")
    print("R8Q_RUNTIME_OK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--providers", action="store_true", help="additional CLI version checks only")
    args = parser.parse_args()
    mode = "providers" if args.providers else "dev"
    target = transport()
    report = probe(target)
    free = report["observations"].get("data_available_kib") or ""
    if not report["target_candidate"] or not free.isdecimal() or int(free) < 2 * 1024 * 1024:
        print("Confirm target identity and at least 2 GiB free. Stopping before upload.", file=sys.stderr)
        return 2
    subprocess.run([ROOT / "tools/builder", "tools/pack-runtime", mode], stdout=sys.stderr, check=True)
    bundle = ROOT / f".local/work/runtime-{mode}.tar"
    if bundle.stat().st_size > 750 * 1024 * 1024:
        raise RuntimeError("Unexpected test bundle size")
    with stage(target, bundle, "runtime") as (temp, _):
        adb(*target, "shell", f"cd {temp} && umask 077 && tar -xf payload && test -d runtime", timeout=240)
        command = (
            f"cd {temp}/runtime && /system/bin/env -i HOME=$PWD/home TMPDIR=$PWD/tmp "
            "CODEX_HOME=$PWD/home/.codex PATH=/system/bin PYTHONHOME=$PWD GIT_CONFIG_NOSYSTEM=1 "
            "LC_ALL=C CI=true GH_NO_UPDATE_NOTIFIER=1 NO_UPDATE_NOTIFIER=1 "
            "VERCEL_TELEMETRY_DISABLED=1 SUPABASE_TELEMETRY_DISABLED=1 "
            "HTTPS_PROXY=http://127.0.0.1:1 HTTP_PROXY=http://127.0.0.1:1 "
            "/system/bin/sh -s || echo R8Q_RUNTIME_FAILED"
        )
        results(adb(*target, "shell", command, stdin=(ROOT / "lab/handset-runtime").read_bytes(),
                    timeout=180), providers=args.providers)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, subprocess.CalledProcessError, OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
