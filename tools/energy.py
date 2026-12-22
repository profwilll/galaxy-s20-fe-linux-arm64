#!/usr/bin/env python3
"""Read the Linux power supply class. Never treat a battery as an AC power meter."""
import argparse
import json
from pathlib import Path
import re
import time

SOURCES = {"Mains", "USB", "USB_DCP", "USB_CDP", "USB_ACA", "USB_C", "USB_PD",
           "USB_PD_DRP", "USB_PD_PPS", "Wireless"}
STATES = {"Charging", "Discharging", "Not charging", "Full", "Unknown"}


def read(path):
    try:
        with path.open(encoding="ascii") as stream:
            return stream.read(64).strip()
    except (OSError, UnicodeError):
        return ""


def number(path, low=0, high=2**63 - 1):
    value = read(path)
    if re.fullmatch(r"-?[0-9]{1,19}", value) and low <= int(value) <= high:
        return int(value)
    return None


def observe(root=Path("/sys/class/power_supply"), elapsed_ms=0):
    try:
        supplies = list(root.iterdir())
    except OSError:
        supplies = []
    external, batteries = [], []
    for item in supplies:
        if read(item / "scope") == "Device":
            continue
        kind = read(item / "type")
        if kind == "Battery":
            state = read(item / "status")
            batteries.append({
                "status": state if state in STATES else None,
                "present": number(item / "present", 0, 1),
                "capacity_pct": number(item / "capacity", 0, 100),
                "temperature_deci_c": number(item / "temp", -1000, 2000),
                "energy_uwh": number(item / "energy_now"),
                "power_uw": number(item / "power_now", -(2**63)),
                "voltage_uv": number(item / "voltage_now"),
                "current_ua": number(item / "current_now", -(2**63)),
            })
        else:
            external.append(number(item / "online", 0, 2) if kind in SOURCES else None)
    online = None
    if any(external):
        online = True
    elif external and None not in external:
        online = False
    return {"elapsed_ms": elapsed_ms, "external_online": online, "battery_count": len(batteries),
            "battery": batteries[0] if len(batteries) == 1 else None}


def summarize(samples, interval_ms):
    def unavailable(reason):
        return {"reason": reason, "average_battery_uw": None, "battery_drop_uwh": None}

    if len(samples) < 2:
        return unavailable("snapshot")
    gaps = [b["elapsed_ms"] - a["elapsed_ms"] for a, b in zip(samples, samples[1:])]
    if any(not 0 < step <= interval_ms * 1.5 for step in gaps):
        return unavailable("sampling_gap")
    if any(row["external_online"] for row in samples):
        return unavailable("external_power")
    if any(row["external_online"] is None for row in samples):
        return unavailable("external_unknown")
    batteries = [row["battery"] for row in samples]
    if not all(b and b["present"] == 1 and b["status"] == "Discharging" for b in batteries):
        return unavailable("no_single_discharging_battery")
    values = [b["energy_uwh"] for b in batteries]
    if None in values or any(b > a for a, b in zip(values, values[1:])):
        return unavailable("energy_unavailable_or_increased")
    drop = values[0] - values[-1]
    if not drop:
        return unavailable("no_resolved_drop")
    return {"reason": "observed_discharge", "battery_drop_uwh": drop,
            "average_battery_uw": drop * 3_600_000 // sum(gaps)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--interval", type=int, default=60, help="seconds")
    args = parser.parse_args()
    if not 1 <= args.samples <= 1441 or not 1 <= args.interval <= 3600:
        parser.error("use 1..1441 samples and intervals of 1..3600 seconds")
    if (args.samples - 1) * args.interval > 86400:
        parser.error("a capture may span at most one day")
    samples = []
    start = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    for index in range(args.samples):
        deadline = start + index * args.interval * 1_000_000_000
        remaining = deadline - time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        if remaining > 0:
            time.sleep(remaining / 1e9)
        stamp = (time.clock_gettime_ns(time.CLOCK_BOOTTIME) - start) // 1_000_000
        samples.append(observe(elapsed_ms=stamp))
    print(json.dumps({"samples": samples, "summary": summarize(samples, args.interval * 1000)},
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
