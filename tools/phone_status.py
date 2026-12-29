#!/usr/bin/python3 -I
"""Summarize one native CVJ1 installation without printing network or device IDs."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


UNITS = ("r8q-qrtr", "r8q-wlfw", "r8q-radio", "r8q-power", "r8q-terminal",
         "r8q-health.timer", "systemd-networkd", "systemd-resolved", "ssh", "tailscaled")
METRICS = ("uptime_s", "online_cpus", "mem_total_kib", "mem_available_kib",
           "load1_milli", "soc_max_milli_c", "battery_deci_c", "battery_pct",
           "battery_uv", "usb_online")


def read(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return ""


def run(*command):
    try:
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL,
                                timeout=10, encoding="utf-8", errors="replace", check=False,
                                env={"PATH": "/usr/local/bin:/usr/bin:/usr/sbin", "LC_ALL": "C"})
        if result.returncode and command[:2] != ("systemctl", "is-active"):
            return ""
        return result.stdout.strip()
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return ""


def record(line):
    try:
        obj = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def metrics(obj):
    if obj.get("arch") != "aarch64":
        return {}
    return {k: obj[k] if type(obj.get(k)) is int else None for k in METRICS}


def history(lines):
    samples = [metrics(record(line)) for line in lines.splitlines() if line.startswith("{")]
    valid = [r for r in samples if r.get("uptime_s") is not None]
    times = sorted(r["uptime_s"] for r in valid)
    result = {"samples": len(valid)}
    if times:
        result["last_uptime_s"] = times[-1]
        result["span_s"] = max(times) - min(times)
        result["longest_gap_s"] = max((b - a for a, b in zip(times, times[1:])), default=None)
    for k in ("soc_max_milli_c", "battery_deci_c", "battery_pct", "mem_available_kib"):
        values = [r[k] for r in valid if r[k] is not None]
        result[k] = [min(values), max(values)] if values else None
    return result


def recent(current, samples):
    now, last = current.get("uptime_s"), samples.get("last_uptime_s")
    return now is not None and last is not None and -10 <= now - last <= 150


def tunnel(data):
    node = data.get("Self")
    return (data.get("BackendState") == "Running" and isinstance(node, dict)
            and node.get("Online") is True and data.get("Health") in (None, []))


def ssh_logins():
    """Match only the phone's OpenSSH acceptance records. Publish key positions only."""
    listing = run("ssh-keygen", "-l", "-E", "sha256", "-f", "/home/operator/.ssh/authorized_keys")
    keys = re.findall(r"^\d+ (SHA256:[A-Za-z0-9+/]{43}) ", listing, re.MULTILINE)
    slots = {}
    for position, key in enumerate(keys, 1):
        slots[key] = position if key not in slots else None
    log = run("journalctl", "--no-pager", "-q", "-b", "-o", "cat", "-n", "4096",
              "--grep=^Accepted publickey for operator from ",
              "_SYSTEMD_UNIT=ssh.service", "_UID=0", "_COMM=sshd-session")
    connection = os.environ.get("SSH_CONNECTION", "").split()
    seen = set()
    candidates = set()
    for line in log.splitlines():
        match = re.fullmatch(r"Accepted publickey for operator from (\S+) port (\d+) "
                             r"ssh2: ED25519 (SHA256:[A-Za-z0-9+/]{43})", line)
        if not match:
            continue
        slot = slots.get(match[3])
        if slot is not None:
            seen.add(slot)
        if len(connection) == 4 and connection[:2] == [match[1], match[2]]:
            candidates.add(slot)
    current = candidates.pop() if len(candidates) == 1 else None
    return {"key_count": len(keys), "seen_this_boot": sorted(seen), "this_login": current}


def inspect():
    marker = Path("/etc/r8q-id")
    try:
        info = marker.lstat()
        permanent = (stat.S_ISREG(info.st_mode) and info.st_uid == 0
                     and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size > 0)
    except OSError:
        permanent = False
    states = run("systemctl", "is-active", *UNITS).splitlines()
    units = {name: len(states) == len(UNITS) and states[i] == "active"
             for i, name in enumerate(UNITS)}
    current = metrics(record(run("r8q-health")))
    samples = history(run("journalctl", "--no-pager", "-q", "-b", "-o", "cat", "-n", "6000",
                          "-u", "r8q-health.service"))
    status = read("/sys/class/power_supply/battery/status")
    checks = {
        "permanent_root_marker": permanent,
        "ufs_ext4": run("findmnt", "-n", "-o", "SOURCE,FSTYPE", "/").split() == ["/dev/sda36", "ext4"],
        "systemd_running": run("systemctl", "is-system-running") == "running",
        "wifi_link": read("/sys/class/net/wlan0/operstate") == "up",
        "wifi_ipv4": " inet " in run("ip", "-4", "-o", "address", "show", "dev", "wlan0", "scope", "global"),
        "tailnet_online": tunnel(record(run("tailscale", "status", "--json"))),
        "ntp": run("timedatectl", "show", "-p", "NTPSynchronized", "--value") == "yes",
        "battery_good": read("/sys/class/power_supply/battery/health") == "Good",
        "sensors": all(current.get(k) is not None for k in METRICS),
        "recent_health_sample": recent(current, samples),
    }
    return {
        "ready": all(checks.values()) and all(units.values()), "checks": checks,
        "reboot_required": Path("/run/reboot-required").is_file(),
        "active": units, "current": current, "recent_this_boot": samples,
        "charge": status if status in ("Full", "Charging", "Discharging", "Not charging") else None,
    }


def main():
    if sys.argv[1:] not in ([], ["--ssh"]):
        sys.exit("Usage: r8q-status [--ssh]")
    if (os.uname().machine != "aarch64" or "-r8q-debian" not in os.uname().release
            or "r8q.target=G780GXXS3CVJ1" not in read("/proc/cmdline").split()
            or read("/proc/1/comm") != "systemd"):
        sys.exit("Requires the native CVJ1 Debian installation.")
    if sys.argv[1:]:
        report = ssh_logins()
        print(json.dumps(report))
        return 0 if report["this_login"] is not None else 1
    report = inspect()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
