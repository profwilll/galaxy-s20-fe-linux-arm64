#!/usr/bin/env python3
"""Check two USB ACM health reports on the diskless, emulated bus."""
import json
import subprocess
import sys

import vm


def verify(text):
    lines = [line for line in text.splitlines() if line.startswith("R8Q_")]
    expected = ["R8Q_EARLY_USB_START", "R8Q_BOUND_1", "R8Q_ACM_1", "R8Q_DETACHED_1",
                "R8Q_BOUND_2", "R8Q_ACM_2", "R8Q_DETACHED_2", "R8Q_EARLY_USB_OK"]
    if [line.split("=", 1)[0] for line in lines] != expected:
        raise ValueError("Unexpected attach, readback or detach sequence")
    results = []
    for i in (2, 5):
        item = json.loads(lines[i].partition("=")[2])
        fields = ("verified_bytes", "uptime_s", "mem_available_kib")
        if (not isinstance(item, dict) or item.get("arch") != "aarch64"
                or any(type(item.get(key)) is not int or item[key] <= 0 for key in fields)
                or item["verified_bytes"] != 4 << 20):
            raise ValueError("Incomplete RAM check on the serial link")
        results.append(item)
    if results[0]["uptime_s"] >= results[1]["uptime_s"]:
        raise ValueError("Stale USB report after rebind")
    return results


def main():
    try:
        output = vm.once("early-usb", "rdinit=/init r8q.acm_test", "R8Q_EARLY_USB_OK", 180,
                         kernel=vm.WORK / "usb-kernel/arch/arm64/boot/Image",
                         initrd=vm.WORK / "early-usb.cpio.gz")
        for item in verify(output):
            print("ACM received verified 4 MiB test at guest uptime", item["uptime_s"])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    print("R8Q_EARLY_USB_ACCEPTED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
