#!/usr/bin/env python3
"""Exercise real OpenSSH and systemd on an offline ARM64 virt machine."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

import vm

WORK = vm.WORK
SERVICES = "ssh tailscaled systemd-networkd r8q-health.timer r8q-job@canary"
JOB = "r8q-job@canary.service"


def keygen(path):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "lab",
                    "-f", path], check=True)


def profile(image, key, mode):
    name = WORK / f"{uuid.uuid4().hex}.ext4"
    try:
        subprocess.run(["fakeroot", "/repo/tools/pack-profile", key.with_suffix(".pub"), name, mode],
                       check=True)
        vm.once("seed", "init=/r8q/seed r8q.seed", "R8Q_SEED_OK", 1200, root=image, profile=name)
        vm.check_disk(image)
    finally:
        name.unlink(missing_ok=True)


class Client:
    def __init__(self, directory, image):
        self.key = directory / "client"
        self.invalid = directory / "untrusted"
        self.known = directory / "known_hosts"
        self.boot = ""
        self.runs = 0
        self.image = image
        keygen(self.key)
        keygen(self.invalid)

    def pin_host(self):
        # Read the offline guest disk via a trusted channel, before opening TCP.
        output = subprocess.check_output([
            "debugfs", "-R", "cat /etc/ssh/ssh_host_ed25519_key.pub", self.image
        ], text=True)
        if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+ lab\n", output):
            raise RuntimeError("Guest host key missing or invalid")
        self.known.write_text("[127.0.0.1]:2222 " + output)

    def request(self, command, *, user="operator", wrong_key=False, timeout=120):
        args = ["ssh", "-T", "-F", "/dev/null", "-p", "2222", "-i",
                self.invalid if wrong_key else self.key, "-o", "IdentitiesOnly=yes",
                "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "UserKnownHostsFile=" + str(self.known),
                "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=10",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
                user + "@127.0.0.1", command]
        return subprocess.run(args, timeout=timeout, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, errors="replace")

    def shell(self, command, **options):
        result = self.request("set -eu; " + command, **options)
        if result.returncode:
            raise RuntimeError(f"SSH command {command!r} failed ({result.returncode}): "
                               + (result.stderr or result.stdout)[-450:])
        return result.stdout.strip()

    def wait_boot(self, proc):
        deadline = time.monotonic() + 600
        last = ""
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("Guest exited before reaching SSH")
            try:
                answer = self.request("cat /proc/sys/kernel/random/boot_id", timeout=25)
                last = answer.stderr[-180:]
                new = answer.stdout.strip()
                if answer.returncode == 0 and new != self.boot and re.fullmatch(r"[0-9a-f-]{36}", new):
                    self.boot = new
                    return
            except subprocess.TimeoutExpired:
                pass
            time.sleep(3)
        raise TimeoutError("Boot or SSH timed out. " + last)

    def check_auth(self):
        for options in ({"wrong_key": True}, {"user": "root"}):
            result = self.request("true", **options)
            if result.returncode != 255 or "Permission denied (publickey)" not in result.stderr:
                raise RuntimeError("Guest did not explicitly deny the negative SSH test")
        print("SSH verified with pinned host key. Invalid key and root denied.", flush=True)

    def check_services(self):
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            status = self.request(f"systemctl is-active {SERVICES}")
            if status.stdout.split() == ["active"] * len(SERVICES.split()):
                break
            time.sleep(3)
        else:
            raise RuntimeError(f"Some services failed to start: {status.stdout}")
        self.shell("test $(id -u) -ne 0; test $(uname -m) = aarch64; "
                   "test $(cat /proc/1/comm) = systemd; test -c /dev/net/tun; "
                   "ip link show tailscale0 >/dev/null; "
                   "systemctl is-enabled ssh tailscaled r8q-health.timer r8q-job@canary >/dev/null")
        # Keep tailnet metadata out of results. This VM must never log into a real account.
        backend = self.shell(
            """tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["BackendState"])'"""
        )
        if backend != "NeedsLogin":
            raise RuntimeError("Unexpected Tailscale state in isolated guest")
        self.shell(f"journalctl -b -u {JOB} --no-pager -o cat | grep -q R8Q_EXPECTED_FAILURE; "
                   f"test $(systemctl show {JOB} -p NRestarts --value) -ge 1")
        print("Active services, TUN, unauthenticated Tailscale and restart verified.", flush=True)

    def checkpoint(self):
        output = self.shell(f"journalctl -b -u {JOB} --no-pager -o cat | grep R8Q_JOB_OK | tail -1")
        match = re.fullmatch(r"R8Q_JOB_OK runs=([0-9]+) result=333383335000", output)
        if not match or int(match[1]) <= self.runs:
            raise RuntimeError(f"Job failed to advance beyond {self.runs}: {output!r}")
        self.runs = int(match[1])
        record = json.loads(self.shell("r8q-health --check"))
        if record["arch"] != "aarch64" or record["verified_bytes"] != 4194304:
            raise RuntimeError("Guest RAM check failed")
        print(f"Job checkpoint {self.runs}, free estimate {record['mem_available_kib']} KiB", flush=True)

    def check_dev(self, clients):
        self.shell("tmux new-session -d -s lab 'sleep 600'")
        self.shell("tmux has-session -t lab; tmux kill-session -t lab")
        self.shell("mkdir project; cd project; git init -q; echo r8q >sample; git add sample; "
                   "git -c user.email=lab@example.invalid -c user.name=lab commit -qm test; "
                   "python3 -m venv --without-pip .venv; .venv/bin/python -c 'import sqlite3'; "
                   """node -e 'if (process.arch !== "arm64") process.exit(1)'""")
        commands = ["git", "gh", "python3", "node", "npm", "tailscale"]
        if clients:
            commands += ["codex", "copilot", "vercel", "supabase", "ai-memory"]
        for name in commands:
            version = self.shell(f"env CI=true NO_COLOR=1 VERCEL_TELEMETRY_DISABLED=1 "
                                 f"timeout 180 {name} --version 2>&1", timeout=200)
            if not re.search(r"\d+\.\d+", version):
                raise RuntimeError(f"No version returned for {name}")
            print(name, version.splitlines()[0][:100], flush=True)

    def persistence(self):
        self.shell("test $(git -C project show HEAD:sample) = r8q; "
                   "journalctl -b -1 -u r8q-job@canary --no-pager -o cat | grep -q R8Q_JOB_OK; "
                   "journalctl -b -1 -u r8q-health --no-pager -o cat | grep -q mem_total_kib")
        print("Previous boot journal, repository and job state persisted.", flush=True)


def exercise(client, mode, minutes):
    for launch, phases in [("warm", ["first", "reboot"]), ("cold", ["cold"])]:
        log = WORK / f"vm-{launch}.log"
        with vm.machine(log, "r8q.lab", root=client.image, ssh=True, reboot=True) as proc:
            for phase in phases:
                start = time.monotonic()
                client.wait_boot(proc)
                print(f"{phase} SSH ready after {time.monotonic() - start:.1f}s", flush=True)
                if phase == "first":
                    client.check_auth()
                client.check_services()
                client.checkpoint()
                if phase == "first":
                    client.check_dev(mode == "clients")
                else:
                    client.persistence()
                if phase == "cold":
                    for _ in range(minutes):
                        time.sleep(60)
                        client.checkpoint()
                client.shell("systemctl is-active r8q-lab-end.path; touch finish-lab")
            if proc.wait(timeout=300) != 0:
                raise RuntimeError("QEMU did not shut down cleanly")
        vm.check_disk(client.image)
    print("R8Q_VM_ACCEPTED", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", action="store_true")
    parser.add_argument("--minutes", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.minutes <= 1440:
        parser.error("minutes must be in the range 0..1440")
    os.umask(0o077)
    mode = "clients" if args.clients else "base"
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as private, vm.copy_disk(vm.BASE) as image:
            client = Client(Path(private), image)
            profile(image, client.key, mode)
            client.pin_host()
            exercise(client, mode, args.minutes)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
