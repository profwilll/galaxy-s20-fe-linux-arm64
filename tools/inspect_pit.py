#!/usr/bin/env python3
"""Compare selected capacities in one CSC's embedded PIT with a private stock Android probe."""
import argparse
import json
import os
from pathlib import Path
import re
import struct
import sys
import tarfile

import compare_probes
import inspect_stock

# See docs/recovery.md for the two independent format references.
HEADER = struct.Struct("<II20x")
ENTRY = struct.Struct("<9I32s64x")
MAX_BYTES = 1 << 20
SELECTED = ("boot", "recovery", "dtbo", "metadata", "cache", "super", "userdata",
            "vbmeta", "vbmeta_samsung", "xbl", "abl", "modem")


def require(condition):
    if not condition:
        raise ValueError("unsupported input")


def parse(data):
    require(HEADER.size <= len(data) <= MAX_BYTES)
    magic, count = HEADER.unpack_from(data)
    require(magic == 0x12349876 and 0 < count <= 1024)
    size = HEADER.size + count * ENTRY.size
    require(len(data) >= size)
    end = data[size:]
    warnings = {}
    if end and (len(data) != (size + 4095) // 4096 * 4096 or any(end)):
        # Observed in public fixtures. Record this suffix without interpreting or removing it.
        require(len(end) in (256, 512))
        warnings["opaque_trailer_bytes"] = len(end)
    entries = {}
    first_xbl = None
    for values in ENTRY.iter_unpack(data[HEADER.size:size]):
        device, blocks, raw = values[1], values[6], values[9]
        name, _, tail = raw.partition(b"\0")
        require(re.fullmatch(rb"[A-Za-z0-9_][A-Za-z0-9_.+-]*", name))
        key = name.decode("ascii").lower()
        if any(tail):
            warnings["nonzero_name_padding"] = warnings.get("nonzero_name_padding", 0) + 1
        if key in entries:
            # OWO3CVI1 supplies two XBL entries on different storage units.
            # Leave XBL unresolved. Do not select either copy by name.
            if key == "xbl" and first_xbl is not None:
                require(device == first_xbl[1] == 8 and values[2] != first_xbl[2]
                        and values[5:7] == first_xbl[5:7] and blocks > 0
                        and {values[7], first_xbl[7]} == {1, 2})
                entries[key] = None
                warnings["repeated_xbl"] = 2
                first_xbl = None
                continue
            require(key not in SELECTED)
            warnings["duplicate_unselected"] = warnings.get("duplicate_unselected", 0) + 1
            continue
        if key == "xbl":
            first_xbl = values
        entries[key] = (device, blocks)
    return entries, count, warnings


def embedded_bytes(path, sha):
    require(path.name.startswith("CSC_") and path.name.endswith(".tar.md5")
            and set(re.findall(r"G78[0-9][A-Z0-9]", path.name.upper())) == {"G780G"})
    with inspect_stock.checked_archive(path, sha) as (source, entries):
        found = [entry for name, entry in entries.items() if ".pit" in name]
        require(len(found) == 1)
        item = found[0]
        require(item["name"].lower().endswith(".pit") and 0 < item["stored_bytes"] <= MAX_BYTES)
        source.seek(item["offset"])
        body = source.read(item["stored_bytes"])
        require(len(body) == item["stored_bytes"])
        return body


def compare_download(reference, capture):
    """Compare the complete table, independently of the suffixes on both media."""
    _, n, _ = parse(reference)
    size = HEADER.size + n * ENTRY.size
    require(len(reference) == size + 512 and len(capture) == 16384
            and len(reference) <= len(capture) and not any(capture[len(reference):]))
    # Parse the bounded table on its own. The final 512 bytes can differ
    # between the signed distribution and a read from Download Mode.
    _, observed, _ = parse(capture[:size])
    require(observed == n)
    return {"header_equal": capture[:HEADER.size] == reference[:HEADER.size],
            "all_entry_bytes_equal": capture[HEADER.size:size] == reference[HEADER.size:size],
            "entry_count": n, "opaque_suffix_equal": capture[size:size + 512] == reference[size:],
            "zero_padding_bytes": len(capture) - len(reference)}


def read_capture(path):
    require(path.is_file() and not path.is_symlink())
    with open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW
                                                            | os.O_NONBLOCK)) as stream:
        return stream.read(16385)


def reference_partitions(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_BYTES)
    probe = compare_probes.load(path)
    props, parts = probe["properties"], probe["partitions"]
    require(probe["model_mismatches"] == [] and props["ro.product.name"] == "r8qxx"
            and props["ro.soc.model"] == "SM8250" and props["ro.product.device"] == "r8q"
            and re.fullmatch(r"G780G[A-Z0-9]{8,12}", props["ro.bootloader"]))
    return parts


def capacities(path):
    parts = reference_partitions(path)
    sizes, blocks = {}, set()
    for name in SELECTED:
        size, node = parts[name]["kib"], parts[name]["block"]
        require(type(size) is int and 0 < size < 1 << 34 and re.fullmatch(r"sd[a-z][1-9][0-9]*", node))
        require(node not in blocks)
        blocks.add(node)
        sizes[name] = size
    return sizes


def compare(sizes, table):
    entries, count_on_disk, warnings = table
    problems = {}
    for name in SELECTED:
        if name not in entries:
            problems[name] = "absent_from_pit"
            continue
        if entries[name] is None:
            problems[name] = "ambiguous_partition"
            continue
        kind, count = entries[name]
        if kind != 8:
            problems[name] = "unverified_storage_type"
        elif not count:
            problems[name] = "unknown_extent"
        elif count * 4 != sizes[name]:
            # Conditional on the samloader-rs interpretation of UFS blocks as 4096 bytes.
            problems[name] = "capacity_mismatch"
    return {"entry_count": count_on_disk, "selected_count": len(SELECTED), "warnings": warnings,
            "assumed_ufs_block_bytes": 4096, "matched_count": len(SELECTED) - len(problems),
            "differences": problems, "embedded_pit": True, "disposition": "stop",
            "flash_authorized": False, "layout_verified": False, "restore_validated": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("csc", type=Path)
    parser.add_argument("--sha256", required=True, help="expected digest of the original CSC package")
    parser.add_argument("--download-pit", type=Path, help="private 16 KiB dump from Download Mode")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        sizes = capacities(args.probe)
        reference = embedded_bytes(args.csc, args.sha256)
        result = compare(sizes, parse(reference))
        if args.download_pit is not None:
            result["download"] = compare_download(reference, read_capture(args.download_pit))
    except (OSError, ValueError, OverflowError, KeyError, TypeError, RecursionError, struct.error, tarfile.TarError):
        print("Stop. Check probe identity, CSC digest, archive layout and PIT format.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 2 if result["differences"] or result["warnings"] else 0


if __name__ == "__main__":
    sys.exit(main())
