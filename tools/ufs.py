#!/usr/bin/env python3
"""Count capacity matches between two private reports. Never infer safe write targets."""
import argparse
import itertools
import json
from pathlib import Path
import re
import sys

import inspect_pit


def require(condition):
    if not condition:
        raise ValueError("Invalid UFS measurements")


def parse(text):
    """Return {LUN: (capacity in 512-byte sectors, {partition: (start, length)})}."""
    require(len(text) <= 128 << 10 and text.isascii())
    lines = text.splitlines()
    require(lines and lines[0] == "R8Q_UFS_BEGIN 1" and lines[-1] == "R8Q_UFS_END")
    disks = {}
    current = None
    for line in lines[1:-1]:
        match = re.fullmatch(r"R8Q_UFS_(UNIT|PART) ([0-7])((?: [1-9][0-9]{0,15}){2,3})", line)
        require(match)
        lun = int(match[2])
        cells = [int(value) for value in match[3].split()]
        if match[1] == "UNIT":
            logical, sectors = cells
            require(logical in (512, 1024, 2048, 4096) and lun not in disks)
            factor = logical // 512
            require(sectors % factor == 0)
            current = lun
            partitions = {}
            disks[lun] = sectors, partitions
        else:
            require(current == lun)
            index, start, length = cells
            require(index <= 128 and index not in partitions)
            require(start % factor == length % factor == 0 and start + length <= sectors)
            require(all(start + length <= a or a + n <= start for a, n in partitions.values()))
            partitions[index] = start, length
    require(disks)
    return disks


def compare(parts, disks):
    """Compare only the capacities and partition numbers observed in the stock probe."""
    expected = {}
    seen = set()
    n = 0
    for name, item in parts.items():
        node, size = item["block"], item["kib"]
        require(type(size) is int and 0 < size < 1 << 34 and node not in seen)
        seen.add(node)
        match = re.fullmatch(r"(sd[a-z])([1-9][0-9]{0,2})?", node)
        require(match)
        index = int(match[2] or 0)
        require(index <= 128 and (index or node == name))
        # Android reports KiB. The Linux sysfs size and start units are always 512 bytes.
        expected.setdefault(match[1], {})[index] = size * 2
        if index:
            n += 1
    require(0 < len(expected) <= 8 and all(0 in sizes for sizes in expected.values()))

    def compatible(sizes, unit):
        sectors, partitions = unit
        return sectors == sizes[0] and all(i in partitions and partitions[i][1] == sizes[i]
                                          for i in sizes if i)

    matches = 0
    if len(expected) == len(disks):
        for order in itertools.permutations(disks.values()):
            if all(compatible(sizes, unit) for sizes, unit in zip(expected.values(), order)):
                matches += 1
    return {"stock_units": len(expected), "observed_units": len(disks), "selected_partitions": n,
            "capacity_assignments": matches, "layout_verified": False, "flash_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path, help="private locked stock report")
    parser.add_argument("capture", type=Path, help="standalone output of src/ufs under Linux")
    args = parser.parse_args()
    try:
        for path, limit in ((args.probe, 1 << 20), (args.capture, 128 << 10)):
            require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit)
        parts = inspect_pit.reference_partitions(args.probe)
        require(set(inspect_pit.SELECTED) <= parts.keys())
        require(all(parts[node]["block"] == node for node in ("sda", "sdb", "sdc", "sdd")))
        summary = compare(parts, parse(args.capture.read_text()))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print("Stop. Expected a complete stock probe and numeric UFS capture.", file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["capacity_assignments"] == 1 else 2


if __name__ == "__main__":
    sys.exit(main())
