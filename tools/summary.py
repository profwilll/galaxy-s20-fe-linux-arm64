#!/usr/bin/env python3
"""Summarize an Android ADB sample stream without publishing raw records."""
import argparse
import json
import math
from statistics import median
import sys

MIB = 1024 * 1024
FIELDS = ("mem_available_kib", "battery_pct", "battery_deci_c", "battery_uv",
          "soc_max_milli_c", "load1_milli", "online_cpus")


def require(test, reason):
    if not test:
        raise ValueError(reason)


def describe(rows, field):
    values = [r[field] for r in rows if r.get(field) is not None]
    require(all(type(v) is int for v in values), "invalid sensor reading")
    return {"min": min(values, default=None), "max": max(values, default=None),
            "readings": len(values)}


def summarize(rows, samples, interval):
    require(len(rows) == samples, "wrong sample count")
    gaps, elapsed = [], []
    wifi = {"associated": 0, "not_associated": 0, "unknown": 0}
    usb = 0
    for n, row in enumerate(rows, 1):
        require(row["sample"] == n and row["arch"] == "aarch64", "sample order or architecture")
        require(row["verified_bytes"] == 4 * MIB and type(row["elapsed_us"]) is int
                and row["elapsed_us"] > 0, "invalid memory check")
        elapsed.append(row["elapsed_us"])
        require(abs(row["host_elapsed_s"] - (n - 1) * interval) <= 3, "sampling delay over 3 s")
        require(type(row["uptime_s"]) is int and row["uptime_s"] > 0, "invalid uptime")
        if n > 1:
            prev = rows[n - 2]
            delta = row["host_elapsed_s"] - prev["host_elapsed_s"]
            require(delta > 0 and abs((row["uptime_s"] - prev["uptime_s"]) - delta) <= 3,
                    "uptime discontinuity")
            gaps.append(delta)
        linked = row.get("wifi_associated")
        wifi["associated" if linked is True else "not_associated" if linked is False else "unknown"] += 1
        usb += int(row.get("usb_online") == 1)
    elapsed.sort()
    return {
        "samples": samples, "duration_s": round(rows[-1]["host_elapsed_s"] - rows[0]["host_elapsed_s"], 3),
        "max_gap_s": round(max(gaps, default=0), 3), "wifi": wifi, "usb_online": usb,
        "ram": {"total_mib": 4 * samples, "median_us": median(elapsed),
                "p95_us": elapsed[math.ceil(0.95 * samples) - 1], "max_us": max(elapsed)},
        "ranges": {field: describe(rows, field) for field in FIELDS},
        "all_links_observed": wifi["associated"] == usb == samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    if not 1 <= args.samples <= 1440 or not 5 <= args.interval <= 3600:
        parser.error("invalid acquisition parameters")
    try:
        rows = []
        for line in sys.stdin:
            require(len(rows) < args.samples and len(line) < 4096, "input longer than expected")
            rows.append(json.loads(line))
        report = summarize(rows, args.samples, args.interval)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as error:
        print("Incomplete or invalid observation:", error, file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["all_links_observed"] else 2


if __name__ == "__main__":
    sys.exit(main())
