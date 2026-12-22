#!/usr/bin/env python3
"""Report only changing Samsung USB vendor/product IDs via read-only Linux sysfs."""
import argparse
import json
from pathlib import Path
import re
import sys
import time

DEVICES = Path("/sys/bus/usb/devices")


def snapshot(devices):
    attached = []
    for entry in devices.iterdir():
        try:
            if (entry / "idVendor").read_text().strip().lower() != "04e8":
                continue
            product = (entry / "idProduct").read_text().strip().lower()
        except FileNotFoundError:
            continue
        if not re.fullmatch("[0-9a-f]{4}", product):
            return {"state": "incomplete"}
        attached.append("04e8:" + product)
    if len(attached) == 1:
        return {"state": "enumerated", "usb_id": attached[0]}
    return {"state": "ambiguous" if attached else "absent"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=0, help="0 = one observation, otherwise 1–3600")
    duration = parser.parse_args().seconds
    if not 0 <= duration <= 3600:
        parser.error("expected 0..3600 seconds")
    started = time.monotonic()
    previous = None
    while True:
        state = snapshot(DEVICES)
        elapsed = time.monotonic() - started
        if state != previous:
            print(json.dumps({"elapsed_s": round(elapsed, 2), **state}), flush=True)
            previous = state
        if elapsed >= duration or state["state"] in {"ambiguous", "incomplete"}:
            return 0 if state["state"] == "enumerated" else 2
        time.sleep(min(0.25, duration - elapsed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except OSError:
        sys.exit("Linux USB sysfs unavailable")
