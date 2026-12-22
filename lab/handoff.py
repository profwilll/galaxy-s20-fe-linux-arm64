#!/usr/bin/env python3
"""Read the two ARM64 Image headers and ask paused QEMU virt where it stages each input."""
import json
import re
import struct
import subprocess
import sys

import vm

MIB = 1 << 20
RAM = 0x40000000
INITRD = vm.WORK / "early.cpio.gz"


def extent(header, size):
    if len(header) != 64 or size < 64:
        raise ValueError("Truncated ARM64 header")
    offset, effective, flags, r2, r3, r4, magic, _ = struct.unpack("<8x6Q4sI", header)
    if magic != b"ARM\x64" or any((r2, r3, r4)) or effective < size:
        raise ValueError("Unexpected image magic, reserved fields or memory requirement")
    # Current build contract only. Earlier kernels and other page sizes need separate checks.
    if offset != 0 or flags != 0b1010:
        raise ValueError("Expected LE, 4 KiB pages, relocatable physical placement and zero text offset")
    return effective


def ranges(report, kernel, initrd):
    names = {str(kernel): "kernel", str(initrd): "initrd", "bootloader": "bootloader", "dtb": "dtb"}
    rows = {}
    for line in report.splitlines():
        if line.startswith("/rom@") or not line.strip():
            continue
        match = re.fullmatch(r'addr=([0-9a-f]+) size=0x([0-9a-f]+) mem=ram name="([^"]+)"', line)
        if not match or match[3] not in names or names[match[3]] in rows:
            raise ValueError("Unexpected QEMU memory record")
        rows[names[match[3]]] = int(match[1], 16), int(match[2], 16)
    return rows


def check(rows, raw, effective, initrd_bytes):
    if set(rows) != {"kernel", "initrd", "dtb", "bootloader"}:
        raise ValueError("Missing or unexpected RAM component")
    start, length = rows["kernel"]
    if length != raw or effective < raw or start % (2 * MIB):
        raise ValueError("Kernel staging size or alignment differs")
    tree, capacity = rows["dtb"]
    if capacity > 2 * MIB or tree % 8:
        raise ValueError("Invalid DTB reservation")
    if rows["initrd"][1] != initrd_bytes:
        raise ValueError("Initrd staging size differs")
    # The whole 896 MiB guest fits in one 1 GiB aligned window, including the initrd.
    if vm.EARLY_MIB != 896:
        raise ValueError("Reassess the memory window for the new guest size")
    top = RAM + vm.EARLY_MIB * MIB
    end = RAM
    for address, size in sorted((rows | {"kernel": (start, effective)}).values()):
        if address < end or size <= 0 or address + size > top:
            raise ValueError("Overlapping components or memory outside guest RAM")
        end = address + size


def inspect(kernel):
    with kernel.open("rb") as stream:
        raw = kernel.stat().st_size
        effective = extent(stream.read(64), raw)
    command = vm.command("rdinit=/init", kernel=kernel, initrd=INITRD)
    command[command.index("-serial") + 1] = "none"
    command += ["-S", "-qmp", "stdio"]
    commands = [{"execute": "qmp_capabilities"},
                {"execute": "human-monitor-command", "arguments": {"command-line": "info roms"}},
                {"execute": "quit"}]
    output = subprocess.check_output(command, input="\n".join(map(json.dumps, commands)) + "\n",
                                     timeout=45, text=True)
    messages = [json.loads(line) for line in output.splitlines()]
    replies = [row["return"] for row in messages if "return" in row]
    if (not messages or "QMP" not in messages[0] or any("error" in row for row in messages)
            or len(replies) != 3 or not isinstance(replies[1], str)):
        raise ValueError("Unexpected QMP response")
    rows = ranges(replies[1], kernel, INITRD)
    check(rows, raw, effective, INITRD.stat().st_size)
    print(json.dumps({"kernel": str(kernel), "staged": rows, "image_extent": effective,
                      "additional_bytes": effective - raw, "environment": "QEMU virt"}, sort_keys=True))


if __name__ == "__main__":
    try:
        for path in (vm.KERNEL, vm.BOARD_KERNEL):
            inspect(path)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
    print("R8Q_VIRTUAL_LAYOUT_OK")
