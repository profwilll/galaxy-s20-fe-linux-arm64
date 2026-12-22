#!/usr/bin/env python3
"""Exercise Linux UFS enumeration with four fixed, disposable, synthetic logical units."""
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import uuid
import zlib

import vm

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ufs

# All lengths and offsets below are 4 KiB logical blocks. Only two units
# have matching capacities. Numbering gaps exercise the GPT parser.
BLOCK = 4096
LAYOUT = {0: (3072, {8: (256, 1024), 25: (2048, 16)}),
          1: (2048, {1: (6, 768)}),
          2: (2048, {1: (6, 1024), 2: (1030, 1013)}),
          3: (4096, {23: (512, 1024), 24: (2048, 1024)})}


def guid(index):
    return uuid.UUID(int=(0x75104537 << 96) + index, version=4).bytes_le


def blank(lun):
    """Build placeholder GPTs with arbitrary identifiers and no filesystems."""
    count, parts = LAYOUT[lun]
    data = bytearray(count * BLOCK)
    struct.pack_into("<B3sB3sII", data, 446, 0, b"\0\2\0", 0xee, b"\xff" * 3, 1, count - 1)
    data[510:512] = b"\x55\xaa"
    table = bytearray(128 * 128)
    for number, (start, length) in parts.items():
        struct.pack_into("<16s16sQQQ72s", table, 128 * (number - 1), guid(0),
                         guid(256 * (lun + 1) + number), start, start + length - 1, 0,
                         f"test{number}".encode("utf-16-le"))
    for here, other, entries in ((1, count - 1, 2), (count - 1, 1, count - 5)):
        header = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000, 92,
                                       0, 0, here, other, 6, count - 6, guid(lun + 1),
                                       entries, 128, 128, zlib.crc32(table)))
        struct.pack_into("<I", header, 16, zlib.crc32(header))
        data[here * BLOCK:here * BLOCK + len(header)] = header
        data[entries * BLOCK:entries * BLOCK + len(table)] = table
    return data


def attach(directory):
    if (not re.fullmatch(r"/tmp/r8q-ufs-[a-z0-9_]+", str(directory))
            or directory.resolve() != directory or any(directory.iterdir())):
        raise ValueError("Expected a new private test directory")
    args = ["-device", "ufs,id=ufs0,serial=LAB"]
    for lun in LAYOUT:
        path = directory / f"lu{lun}"
        with path.open("xb") as image:
            image.write(blank(lun))
        args += ["-drive", f"file={path},if=none,id=lu{lun},format=raw,readonly=on",
                 "-device", f"ufs-lu,drive=lu{lun},bus=ufs0,lun={lun}"]
    return args


def verify(text):
    rows = [line for line in text.splitlines() if line.startswith("R8Q_")]
    if "Kernel panic" in text or not rows or rows[-1] != "R8Q_UFS_DONE":
        raise RuntimeError("Incomplete run. Inspect ufs.log")
    capture = "\n".join(rows[:-1]) + "\n"
    disks = ufs.parse(capture)
    expected = {lun: (count * 8, {n: (start * 8, length * 8) for n, (start, length) in parts.items()})
                for lun, (count, parts) in LAYOUT.items()}
    if disks != expected or any(row.split()[2] != "4096" for row in rows if row.startswith("R8Q_UFS_UNIT ")):
        raise RuntimeError("Unexpected virtual UFS geometry")
    # Reverse the order of whole disks relative to the emulated SCSI addresses.
    selected = {f"sd{letter}": {"block": f"sd{letter}", "kib": units * 4}
                for letter, (units, _) in zip("dcba", LAYOUT.values())}
    if ufs.compare(selected, disks)["capacity_assignments"] != 2:
        raise RuntimeError("Identical capacities must be ambiguous")
    selected["test"] = {"block": "sdb2", "kib": 4052}
    if ufs.compare(selected, disks)["capacity_assignments"] != 1:
        raise RuntimeError("Additional size did not narrow the candidates")
    selected["test"]["kib"] += 4
    if ufs.compare(selected, disks)["capacity_assignments"] != 0:
        raise RuntimeError("Missed a one-block discrepancy")
    return capture


def run():
    os.umask(0o077)
    kernel = vm.WORK / "ufs-kernel/arch/arm64/boot/Image"
    initrd = vm.WORK / "ufs.cpio.gz"
    flags = "rdinit=/init r8q.ufs_test"
    control = vm.once("ufs-absent", flags, "R8Q_UFS_ABSENT", 120, initrd=initrd, kernel=kernel)
    if [line for line in control.splitlines() if line.startswith("R8Q_")] != ["R8Q_UFS_ABSENT"]:
        raise RuntimeError("Unexpected storage in negative control")
    log = vm.WORK / "ufs.log"
    with tempfile.TemporaryDirectory(prefix="r8q-ufs-", dir="/tmp") as tmp:
        directory = Path(tmp)
        args = vm.command(flags, initrd=initrd, kernel=kernel) + attach(directory)
        with log.open("wb") as output:
            subprocess.run(args, check=True, timeout=180, stdin=subprocess.DEVNULL,
                           stdout=output, stderr=subprocess.STDOUT)
        for lun in LAYOUT:
            with (directory / f"lu{lun}").open("rb") as file:
                if hashlib.file_digest(file, "sha256").digest() != hashlib.sha256(blank(lun)).digest():
                    raise RuntimeError("Synthetic media changed during observation")
    text = log.read_text(errors="replace")
    capture = verify(text)
    if "Failed getting max supported power mode" in text:
        print("R8Q_UFS_POWER_MODE_UNAVAILABLE")
    if "failed to set timestamp" in text:
        print("R8Q_UFS_TIMESTAMP_REFUSED")
    (vm.WORK / "ufs-synthetic.txt").write_text(capture)
    print("R8Q_UFS_GEOMETRY_OK\nR8Q_UFS_UNCHANGED")


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
