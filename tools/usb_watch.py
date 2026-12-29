#!/usr/bin/env python3
"""Watch Samsung USB IDs, optionally following one physical port through native boot."""
import argparse
import json
from pathlib import Path
import re
import sys
import time

DEVICES = Path("/sys/bus/usb/devices")


def native_gadget(entry):
    """Recognize the strings requested by PID 1 or the downstream ACM override."""
    def attr(name):
        return (entry / name).read_text().strip()

    if (attr("idVendor"), attr("idProduct")) != ("1d6b", "0104"):
        return False
    strings = attr("manufacturer"), attr("product")
    if strings == ("r8q", "r8q bringup"):
        return True
    # CONFIG_USB_ANDROID_SAMSUNG_COMPOSITE replaces both strings when the
    # UDC binds. Require the observed two-interface communications device.
    return (strings == ("SAMSUNG", "SAMSUNG_Android") and
            attr("bDeviceClass") == "02" and attr("bNumInterfaces") == "2")


def snapshot(devices, port=None):
    if port and not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*(?:\.[1-9][0-9]*)*", port):
        raise ValueError("invalid port")
    attached = []
    for entry in devices.iterdir():
        if port and entry.name != port:
            continue
        try:
            vendor = (entry / "idVendor").read_text().strip().lower()
            if vendor != "04e8" and not port:
                continue
            product = (entry / "idProduct").read_text().strip().lower()
            if vendor != "04e8" and not native_gadget(entry):
                return {"state": "other"}
        except FileNotFoundError:
            continue
        if not re.fullmatch("[0-9a-f]{4}", product):
            return {"state": "incomplete"}
        attached.append(vendor + ":" + product)
    if len(attached) == 1:
        return {"state": "enumerated", "usb_id": attached[0]}
    return {"state": "ambiguous" if attached else "absent"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=0, help="0 = one observation, otherwise 1–3600")
    parser.add_argument("--port", help="follow the original physical USB port through gadget re-enumeration")
    args = parser.parse_args()
    duration = args.seconds
    if not 0 <= duration <= 3600:
        parser.error("expected 0..3600 seconds")
    started = time.monotonic()
    previous = None
    while True:
        state = snapshot(DEVICES, args.port)
        elapsed = time.monotonic() - started
        if state != previous:
            print(json.dumps({"elapsed_s": round(elapsed, 2), **state}), flush=True)
            previous = state
        if elapsed >= duration or state["state"] in {"ambiguous", "incomplete", "other"}:
            return 0 if state["state"] == "enumerated" else 2
        time.sleep(min(0.25, duration - elapsed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError):
        sys.exit("Linux USB sysfs unavailable")
