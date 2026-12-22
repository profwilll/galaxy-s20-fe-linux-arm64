#!/usr/bin/env python3
"""Compare two locally compiled SM8250 trees. No access to hardware or live RAM."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

WORK = Path("/work")
PARENT = "/reserved-memory"


def extent(address, length):
    if address < 0 or length <= 0 or address + length > 1 << 64:
        raise ValueError("Invalid reserved range")
    return address, address + length


def cells(text):
    parts = text.split()
    if not parts or not all(re.fullmatch("[0-9a-fA-F]{1,8}", x) for x in parts):
        raise ValueError("Expected nonempty 32-bit hexadecimal cells")
    return [int(x, 16) for x in parts]


def pairs(text):
    words = cells(text)
    if len(words) % 4:
        raise ValueError("Truncated address or size")
    return [extent(words[i] << 32 | words[i+1], words[i+2] << 32 | words[i+3])
            for i in range(0, len(words), 4)]


def region(name, reg, size, no_map, reusable, no_ship=None):
    if any(v not in ("", None) for v in (no_map, reusable, no_ship)) or (no_map == reusable == ""):
        raise ValueError("Unexpected or incompatible reserved memory flags")
    data = {"node": name, "no_map": no_map == "", "reusable": reusable == "", "no_ship": no_ship == ""}
    if reg is not None:
        return dict(data, ranges=pairs(reg))
    words = cells(size or "")
    if len(words) != 2 or not any(words):
        raise ValueError("Unknown dynamic reservation")
    return dict(data, size=words[0] << 32 | words[1])


def reserve_block(data):
    if len(data) < 40:
        raise ValueError("Truncated FDT header")
    magic, size, structure, strings, offset, version = struct.unpack_from(">6I", data)
    end = min(structure, strings)
    if (magic != 0xd00dfeed or version != 17 or len(data) != size or offset % 8 or
            not 40 <= offset < end <= max(structure, strings) <= size):
        raise ValueError("Expected a single complete dtc-generated version 17 FDT")
    for pos in range(offset, end - 15, 16):
        start, length = struct.unpack_from(">QQ", data, pos)
        if not start and not length:
            return
        yield dict(node=f"memreserve@{start:x}", ranges=[extent(start, length)],
                   no_map=False, reusable=False)
    raise ValueError("Missing memory reservation terminator")


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 << 20:
        raise ValueError("Expected a small, locally generated DTB")
    data = path.read_bytes()
    result = {"sha256": hashlib.sha256(data).hexdigest(), "fixed": list(reserve_block(data)),
              "dynamic": [], "skipped": []}

    def fetch(*args):
        return subprocess.check_output(["fdtget", *args], text=True, timeout=15).splitlines()

    def props(nodes, names, kind="x"):
        args = [item for node in nodes for prop in names for item in (node, prop)]
        values = fetch("-t", kind, "-d", "-", path, *args)
        if len(values) != len(nodes) * len(names):
            raise ValueError("Unexpected fdtget results")
        return [None if val == "-" else val for val in values]

    if (props(["/", PARENT], ["#address-cells", "#size-cells"]) != ["2"] * 4 or
            props([PARENT], ["ranges"]) != [""] or
            props([PARENT], ["status"], "s")[0] not in (None, "okay", "ok")):
        raise ValueError("Expected enabled 64-bit reservations with empty ranges")
    names = fetch("-l", path, PARENT)
    if not 1 <= len(names) <= 256 or len(names) != len(set(names)):
        raise ValueError("Unsupported reserved-memory children")
    nodes = [PARENT + "/" + name for name in names]
    states = props(nodes, ["status"], "s")
    properties = props(nodes, ["reg", "size", "no-map", "reusable", "no-ship"])
    for index, name in enumerate(names):
        if states[index] not in (None, "okay", "ok"):
            result["skipped"].append(name)
            continue
        item = region(name, *properties[5 * index:5 * index + 5])
        result["fixed" if "ranges" in item else "dynamic"].append(item)
    return result


def union(ranges):
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        else:
            merged.append((start, end))
    return merged


def difference(first, second):
    """Half-open portions of first outside the union of second."""
    other = union(second)
    segments = []
    for start, end in union(first):
        for left, right in other:
            if left >= end:
                break
            if left > start:
                segments.append((start, left))
            start = max(start, right)
            if start >= end:
                break
        if start < end:
            segments.append((start, end))
    return segments


def compare(mainline, downstream):
    def ranges(tree, flag):
        return [span for item in tree["fixed"] if flag is None or item[flag] for span in item["ranges"]]

    result = {}
    for name, first, second in (("mainline", mainline, downstream), ("downstream", downstream, mainline)):
        for flag in (None, "no_map", "reusable"):
            gaps = difference(ranges(first, flag), ranges(second, flag))
            label = name + ("_" + flag if flag else "") + "_only"
            result[label] = {"bytes": sum(b - a for a, b in gaps),
                             "ranges": [[hex(a), hex(b)] for a, b in gaps]}
    alternate = {"fixed": [item for item in downstream["fixed"] if not item.get("no_ship")]}
    gaps = difference(ranges(alternate, None), ranges(mainline, None))
    result["downstream_only_if_no_ship_omitted"] = {
        "bytes": sum(b - a for a, b in gaps), "ranges": [[hex(a), hex(b)] for a, b in gaps]}
    return result


def main():
    os.umask(0o077)
    base = read(WORK / "kernel/sm8250-samsung-r8q-headless.dtb")
    report = {"mainline": base, "reference": {}, "differences": {},
              "unit": "bytes", "intervals": "[start,end)", "status": "manual review required"}
    for rev in ("03", "06"):
        reference = read(WORK / f"reference/candidate-{rev}.dtb")
        delta = compare(base, reference)
        report["reference"][rev] = reference
        report["differences"][rev] = delta
        print(f"r{rev} downstream-only fixed ranges", delta["downstream_only"])
    with tempfile.TemporaryDirectory(dir=WORK) as directory:
        path = Path(directory) / "memory-map.json"
        path.write_text(json.dumps(report, indent=2) + "\n")
        path.replace(WORK / path.name)
    print("R8Q_MEMORY_REVIEW_REQUIRED. Excludes runtime fixups and actual bootloader reservations.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
