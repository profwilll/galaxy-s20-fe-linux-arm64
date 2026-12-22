#!/usr/bin/env python3
"""Check stock Wi-Fi by sending 10 ICMP echoes only to this workstation."""
import ipaddress
import json
import re
import subprocess
import sys

from phone import adb, probe, transport

PRIVATE = [ipaddress.ip_network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def peer(links, phone):
    handset = ipaddress.IPv4Interface(phone)
    candidates = []
    for link in links:
        if not link["ifname"].startswith("wl"):
            continue
        for item in link["addr_info"]:
            host = ipaddress.IPv4Interface(f"{item['local']}/{item['prefixlen']}")
            if (host.network == handset.network and host.ip != handset.ip
                    and any(host.network.subnet_of(lan) for lan in PRIVATE)
                    and host.ip not in (host.network.broadcast_address, host.network.network_address)):
                candidates.append(host.ip)
    if len(candidates) != 1:
        raise ValueError("Expected one Wi-Fi workstation address on the same private subnet")
    return candidates[0]


def summarize(message):
    match = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", message)
    if not match:
        raise ValueError("No usable ICMP counters")
    data = {"sent": int(match[1]), "replies": int(match[2])}
    rtt = re.search(r"min/avg/max[^=]*=\s*([\d.]+)/([\d.]+)/([\d.]+)", message)
    if rtt:
        data.update({"min_ms": float(rtt[1]), "avg_ms": float(rtt[2]), "max_ms": float(rtt[3])})
    return data


def main():
    target = transport()
    info = probe(target)
    if not info["target_candidate"] or info["observations"]["wifi"] != "associated":
        sys.exit("Require a matching USB phone with associated Wi-Fi")
    source = adb(*target, "shell", "ip -4 -o addr show wlan0 | awk '$3==\"inet\" {print $4}'")
    links = json.loads(subprocess.check_output(["ip", "-j", "-4", "addr", "show", "up"], timeout=5))
    endpoint = peer(links, source.decode().strip())
    # Binding a device needs privileges on stock Android. Confirm the actual
    # route and bind the local Wi-Fi address instead.
    origin = ipaddress.IPv4Interface(source.decode().strip()).ip
    script = (f"ip -4 route get {endpoint} | grep -qw 'dev wlan0' || exit 1\n"
              f"ping -n -I {origin} -c 10 -w 20 {endpoint} 2>/dev/null || true\n")
    response = adb(*target, "shell", "sh", "-s", stdin=script.encode(), timeout=30)
    data = summarize(response.decode(errors="replace"))
    print(json.dumps(data, sort_keys=True))
    return 0 if data["sent"] == data["replies"] == 10 else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, RuntimeError, subprocess.SubprocessError):
        sys.exit("Wi-Fi check unavailable. Verify ADB, the shared private LAN and ICMP policy.")
