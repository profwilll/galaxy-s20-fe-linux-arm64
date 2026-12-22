#!/usr/bin/env python3
"""Produce a local migration inventory without repository names, paths or secrets."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess

TOOLS = """adb fastboot gh git bash make cc clang python3 python uv go cargo java tmux
screen ssh sshd tailscale docker podman rclone codex copilot claude gemini omniroute
ai-memory node npm bun deno pnpm vercel supabase qemu-aarch64 qemu-system-aarch64
aarch64-linux-gnu-gcc""".split()
UNITS = ["ssh", "tailscaled", "docker", "cron", "systemd-journald", "NetworkManager"]
USER_UNITS = ["ai-memory", "omniroute", "rclone-gdrive"]
MARKERS = {"git": ".git", "node": "package.json", "gradle": "gradlew",
           "android": "android", "python": "pyproject.toml", "requirements": "requirements.txt",
           "supabase": "supabase", "vercel": ".vercel", "github": ".github"}
NPM = {"codex": "@openai/codex", "copilot": "@github/copilot",
       "omniroute": "omniroute", "vercel": "vercel", "npm": "npm"}


def query(*args):
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                check=False, timeout=5, env={"PATH": os.environ.get("PATH", ""),
                                "LC_ALL": "C", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"})
        return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def active(units, user=False):
    flags = ["--user"] if user else []
    states = query("systemctl", *flags, "is-active", *[u + ".service" for u in units]).splitlines()
    return {u: s if s in {"active", "inactive", "failed", "activating"} else "unknown"
            for u, s in zip(units, states if len(states) == len(units) else ["unknown"] * len(units))}


def node_package(binary, name):
    resolved = shutil.which(binary)
    if resolved is None:
        return None
    # Restrict the read to the named package installed next to that binary.
    path = Path(resolved).resolve()
    for parent in path.parents:
        if not parent.as_posix().endswith("/node_modules/" + name):
            continue
        try:
            data = json.loads((parent / "package.json").read_text())
            version = data.get("version", "")
            if data.get("name") == name and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
                return version
        except (OSError, ValueError, TypeError):
            return None
    return None


def version(*args):
    match = re.search(r"\b[vV]?(\d+\.\d+(?:\.\d+)?)\b", query(*args))
    return match[1] if match else None


def projects(directory):
    # Only test marker existence. Never read tracked files, remotes or environments.
    skip = Path(__file__).resolve().parents[1]
    items = [p for p in directory.iterdir() if p.is_dir() and not p.is_symlink()
             and p.resolve() != skip and (p / ".git").exists()]
    return {key: sum((item / marker).exists() for item in items)
            for key, marker in MARKERS.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects", type=Path, help="one level of Git projects to count")
    args = parser.parse_args()
    report = {
        "schema": 1,
        "system": platform.freedesktop_os_release()["PRETTY_NAME"],
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "memory_mib": os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (1 << 20),
        "on_path": sorted(name for name in TOOLS if shutil.which(name)),
        "active_system": active(UNITS), "active_user": active(USER_UNITS, True),
        "versions": {
            "python3": platform.python_version(), "node": version("node", "--version"),
            "git": version("git", "--version"), "gh": version("gh", "--version"),
            "docker_client": version("docker", "--version"), "tailscale": version("tailscale", "version"),
            **{name: node_package(name, package) for name, package in NPM.items()},
        },
    }
    if args.projects:
        if not args.projects.is_dir():
            parser.error("the selected projects directory does not exist")
        report["projects"] = projects(args.projects)
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
