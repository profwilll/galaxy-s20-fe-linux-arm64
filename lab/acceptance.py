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
VERIFY = "/usr/local/libexec/r8q-lab-check-state"


def version_number(output):
    match = re.search(r"(?<![0-9.])([0-9]+\.[0-9]+\.[0-9]+)(?![0-9]|\.[0-9])", output)
    if not match:
        raise ValueError("Expected a three-part version in CLI output")
    return match[1]


def keygen(path):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "lab",
                    "-f", path], check=True)


def require_markers(console, expected):
    seen = [line for line in console.splitlines() if line in expected]
    if seen != list(expected):
        raise RuntimeError(f"Unexpected transport evidence. Expected {expected}, got {seen}")


def profile(image, key, mode, *, board=False):
    name = WORK / f"{uuid.uuid4().hex}.ext4"
    try:
        subprocess.run(["fakeroot", "/repo/tools/pack-profile", key.with_suffix(".pub"), name, mode],
                       check=True)
        if mode == "usb":
            console = vm.once("usb-test", "init=/r8q/seed r8q.seed r8q.usb_test", "R8Q_SEED_OK",
                              1200, root=image, profile=name,
                              kernel=WORK / "usb-kernel/arch/arm64/boot/Image")
            markers = ["R8Q_USB_BOUND", "R8Q_ACM_OK", "R8Q_NCM_OK", "R8Q_USB_SSH_OK",
                       "R8Q_USB_DETACHED", "R8Q_SEED_OK"]
            require_markers(console, markers)
            print(*markers[:-1], sep="\n", flush=True)
        elif mode == "tailnet":
            console = vm.once("tailnet-test", "init=/r8q/seed r8q.seed r8q.net_test", "R8Q_SEED_OK",
                              1200, root=image, profile=name)
            markers = ["R8Q_TUNNEL_OK", "R8Q_TAILNET_SSH_OK", "R8Q_TAILNET_RECONNECTED",
                       "R8Q_SEED_OK"]
            require_markers(console, markers)
            print(*markers[:-1], sep="\n", flush=True)
        elif mode in ("wifi", "wifi-tailnet", "wifi-clock"):
            flags = "init=/r8q/seed r8q.seed r8q.wifi_test"
            vm.once("wifi-seed", flags, "R8Q_SEED_OK", 1200, root=image, profile=name)
        else:
            vm.once("seed", "init=/r8q/seed r8q.seed", "R8Q_SEED_OK", 1200, root=image,
                    profile=name, kernel=vm.BOARD_KERNEL if board else vm.KERNEL)
        vm.check_disk(image)
    finally:
        name.unlink(missing_ok=True)


def usb_managed(image):
    flags = "r8q.lab r8q.usb_test r8q.usb_networkd net.ifnames=0 systemd.show_status=0"
    markers = ["R8Q_USB_AUTO_ADDRESS", "R8Q_USB_AUTO_SSH", "R8Q_USB_LINK_LOST",
               "R8Q_USB_AUTO_RETURNED", "R8Q_USB_NETWORKD_OK"]
    console = vm.once("usb-networkd", flags, markers[-1], 1100, root=image,
                      kernel=WORK / "usb-kernel/arch/arm64/boot/Image")
    require_markers(console, markers)
    print(*markers, sep="\n", flush=True)
    vm.check_disk(image)


def wifi(image, *, tunnel=False, clock=False):
    flags = "r8q.lab r8q.wifi_test net.ifnames=0 systemd.show_status=0"
    if clock:
        # Leave all synthetic dates behind real time, including the second sync.
        flags += f" r8q.clock_test r8q.clock_epoch={int(time.time()) - 3600}"
    if tunnel:
        flags += " r8q.net_test"
        plan = [("tailnet", ["R8Q_WIFI_TUNNEL_OK", "R8Q_TMUX_WAITING", "R8Q_WIFI_DOWN",
                             "R8Q_WIFI_TUNNEL_DOWN",
                             "R8Q_WIFI_JOB_ADVANCED", "R8Q_WIFI_REJOINED",
                             "R8Q_WIFI_TUNNEL_RECOVERED", "R8Q_TMUX_RESUMED"])]
    else:
        plan = [("first", ["R8Q_WIFI_DOWN", "R8Q_WIFI_REJOINED"]), ("cold", ["R8Q_WIFI_COLD_OK"])]
    for stage, events in plan:
        console = vm.once(f"wifi-{stage}", flags, "R8Q_WIFI_DONE", 1200, root=image,
                          kernel=WORK / "wifi-kernel/arch/arm64/boot/Image")
        markers = ["R8Q_REGDB_REFUSED", "R8Q_REGDB_OK"]
        if clock:
            markers += ["R8Q_CLOCK_FLOOR" if stage == "cold" else "R8Q_CLOCK_BEHIND",
                        "R8Q_CLOCK_SYNCED"]
        markers += ["R8Q_WIFI_SSH_OK", *events, "R8Q_WIFI_DONE"]
        require_markers(console, markers)
        print(*markers[:-1], sep="\n", flush=True)
        vm.check_disk(image)


class Client:
    def __init__(self, directory, image, *, clients=False):
        self.key = directory / "client"
        self.invalid = directory / "untrusted"
        self.known = directory / "known_hosts"
        self.boot = ""
        self.runs = 0
        self.clients = clients
        self.agent_runs = 0
        self.agent_boot = ""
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

    def request(self, command, *, user="operator", wrong_key=False, timeout=120, input_text=None):
        args = ["ssh", "-T", "-F", "/dev/null", "-p", "2222", "-i",
                self.invalid if wrong_key else self.key, "-o", "IdentitiesOnly=yes",
                "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "UserKnownHostsFile=" + str(self.known),
                "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=10",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
                user + "@127.0.0.1", command]
        return subprocess.run(args, timeout=timeout, input=input_text,
                              stdin=subprocess.DEVNULL if input_text is None else None,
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

    def verify_command(self):
        return f"{VERIFY} {self.boot}" + (" agent" if self.clients else "")

    def check_services(self):
        deadline = time.monotonic() + (420 if self.clients else 300)
        reason = None
        while time.monotonic() < deadline:
            status = self.request(self.verify_command())
            if status.returncode == 0:
                break
            if "unexpected reboot" in status.stderr:
                raise RuntimeError("Unexpected reboot during service startup")
            if "unexpected agent restart" in status.stderr:
                print("Agent startup check:", status.stderr.strip()[-60:], flush=True)
                # Reproduce interactively as the non-root operator to get a safe reason.
                self.shell("/usr/local/libexec/r8q-lab-codex", timeout=360)
                raise RuntimeError("Supervised agent restarted unexpectedly. Operator CLI succeeded.")
            message = status.stderr.strip()[-220:] or "waiting for a service observation"
            if message != reason:
                reason = message
                print("Startup check:", reason, flush=True)
            time.sleep(5)
        else:
            raise RuntimeError(f"Services failed to become ready: {status.stderr[-400:]}")
        self.shell("test $(id -u) -ne 0; test $(uname -m) = aarch64; "
                   "test $(cat /proc/1/comm) = systemd")
        # Keep tailnet metadata out of results. This VM must never log into a real account.
        backend = self.shell(
            """tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["BackendState"])'"""
        )
        if backend != "NeedsLogin":
            raise RuntimeError("Unexpected Tailscale state in isolated guest")
        print("Active services, TUN, unauthenticated Tailscale and restart verified.", flush=True)

    def checkpoint(self):
        state = json.loads(self.shell(self.verify_command()))
        if self.clients:
            count = state["agent_runs"]
            if count < self.agent_runs or (self.boot != self.agent_boot and count == self.agent_runs):
                raise RuntimeError("Agent progress lost across boots")
            self.agent_boot = self.boot
            self.agent_runs = count
            print(f"Supervised agent completions {count}", flush=True)
            print("Agent cgroup", json.dumps(state["agent_metrics"], sort_keys=True), flush=True)
        if state["runs"] <= self.runs:
            raise RuntimeError("Job failed to advance between observations")
        self.runs = state["runs"]
        record = json.loads(self.shell("r8q-health --check"))
        if record["arch"] != "aarch64" or record["verified_bytes"] != 4194304:
            raise RuntimeError("Guest RAM check failed")
        sample = {key: state[key] for key in ("samples", "age_s", "max_gap_s", "agent_ms")}
        sample["ram_us"] = record["elapsed_us"]
        print("Observation", json.dumps(sample, sort_keys=True), flush=True)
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
            try:
                print(name, version_number(version), flush=True)
            except ValueError as exc:
                raise RuntimeError(f"No version returned for {name}") from exc

        if clients:
            marker = self.shell("/usr/local/libexec/r8q-lab-codex", timeout=360)
            if marker != "R8Q_CODEX_TOOL_OK":
                raise RuntimeError("Offline agent loop did not complete")
            print(marker, flush=True)
            print("Codex sandbox denied a write to the test workspace.", flush=True)
            output = self.shell("/usr/local/libexec/r8q-lab-clients", timeout=1800)
            expected = ["R8Q_GH_CONFIG_OK", "R8Q_VERCEL_PREF_OK", "R8Q_SUPABASE_PROJECT_OK",
                        "R8Q_AI_MEMORY_OK"]
            require_markers(output, expected)
            print(*expected, sep="\n", flush=True)

    def persistence(self):
        self.shell("test $(git -C project show HEAD:sample) = r8q; "
                   "journalctl -b -1 -u r8q-job@canary --no-pager -o cat | grep -q R8Q_JOB_OK; "
                   "journalctl -b -1 -u r8q-health --no-pager -o cat | grep -q mem_total_kib")
        print("Previous boot journal, repository and job state persisted.", flush=True)


def exercise(client, mode, minutes, *, board=False):
    for launch, phases in [("warm", ["first", "reboot"]), ("cold", ["cold"])]:
        log = WORK / f"vm-{launch}.log"
        with vm.machine(log, "r8q.lab", root=client.image, ssh=True, reboot=True,
                        kernel=vm.BOARD_KERNEL if board else vm.KERNEL) as proc:
            for phase in phases:
                start = time.monotonic()
                client.wait_boot(proc)
                print(f"{phase} SSH ready after {time.monotonic() - start:.1f}s", flush=True)
                if board:
                    release = client.shell("uname -r")
                    vm.verify_board_release(release)
                    print(f"Board lab build verified over SSH: {release}", flush=True)
                if phase == "first":
                    client.check_auth()
                client.check_services()
                client.checkpoint()
                if phase == "first":
                    client.check_dev(mode == "clients")
                else:
                    client.persistence()
                if phase == "cold":
                    baseline = client.agent_runs
                    since = time.monotonic()
                    for step in range(1, minutes + 1):
                        remaining = since + 60 * step - time.monotonic()
                        if remaining <= 0:
                            raise RuntimeError("A previous observation exceeded one minute")
                        time.sleep(remaining)
                        client.checkpoint()
                    duration = time.monotonic() - since
                    if client.clients and client.agent_runs - baseline < minutes // 11:
                        raise RuntimeError("Insufficient supervised agent completions")
                    if minutes:
                        print(f"Observed {minutes} intervals over {duration:.1f}s", flush=True)
                client.shell("systemctl is-active r8q-lab-end.path; touch finish-lab")
            if proc.wait(timeout=300) != 0:
                raise RuntimeError("QEMU did not shut down cleanly")
        vm.check_disk(client.image)
    print("R8Q_VM_ACCEPTED", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    profile_type = parser.add_mutually_exclusive_group()
    profile_type.add_argument("--clients", action="store_true")
    for name in ("usb", "tailnet", "wifi", "wifi-tailnet", "wifi-clock"):
        profile_type.add_argument("--" + name, action="store_const", dest="transport", const=name)
    parser.add_argument("--board", action="store_true", help="use the experimental board Image on virt")
    parser.add_argument("--minutes", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.minutes <= 1440:
        parser.error("minutes must be in the range 0..1440")
    if args.transport and args.board:
        parser.error("transport profiles use their own kernels")
    if args.transport and args.minutes:
        parser.error("transport profiles have a fixed duration")
    os.umask(0o077)
    mode = "clients" if args.clients else "base"
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as private, vm.copy_disk(vm.BASE) as image:
            vm.check_disk(image)
            vm.audit_base(image)
            client = Client(Path(private), image, clients=args.clients)
            if args.transport:
                profile(image, client.key, args.transport)
                if args.transport == "usb":
                    usb_managed(image)
                if args.transport.startswith("wifi"):
                    wifi(image, tunnel=args.transport == "wifi-tailnet",
                         clock=args.transport == "wifi-clock")
                tag = args.transport.upper().replace("-", "_")
                print(f"R8Q_{tag}_ACCEPTED", flush=True)
                return 0
            profile(image, client.key, mode, board=args.board)
            client.pin_host()
            exercise(client, mode, args.minutes, board=args.board)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
