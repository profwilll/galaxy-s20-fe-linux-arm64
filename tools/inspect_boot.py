#!/usr/bin/env python3
"""Report a private Android v2 boot layout without dumping command lines or extracting files."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

import inspect_dtbo as dt

HEADER_SIZE = 1660
MAX_IMAGE = 128 << 20


def describe_trees(data, index):
    dt.require(0 <= index < 256 and 40 <= len(data) <= dt.MAX_IMAGE, "invalid DTB section or index")
    if struct.unpack_from(">I", data)[0] == dt.MAGIC:
        table = dt.inspect(data, index)
        return {"format": "dt_table_v0", "entries": table["entries"], "selected": table["selected"]}
    cursor, count = 0, 0
    result = None
    while cursor < len(data):
        dt.require(count < 256 and len(data) - cursor >= 40, "trailing or truncated FDT data")
        magic, size = struct.unpack_from(">II", data, cursor)
        dt.require(magic == dt.FDT and 40 <= size <= len(data) - cursor, "invalid FDT framing")
        if count == index:
            blob = data[cursor:cursor + size]
            result = {"index": count, "board_id_cells": dt.board_cells(blob),
                      "tree_offset": cursor, "tree_bytes": size,
                      "tree_sha256": hashlib.sha256(blob).hexdigest()}
        cursor += size
        count += 1
    dt.require(result is not None, "DTB index outside image")
    return {"format": "concatenated", "entries": count, "selected": result}


def inspect(image, index, partition_kib):
    dt.require(HEADER_SIZE <= len(image) <= min(MAX_IMAGE, partition_kib * 1024),
               "boot image truncated or larger than the supplied partition or lab limit")
    magic, kernel, _, ramdisk, _, second, _, _, page, version, _ = struct.unpack_from("<8s10I", image)
    dt.require(magic == b"ANDROID!" and version == 2, "expected an Android boot header v2")
    recovery, offset, header, trees, _ = struct.unpack_from("<IQIIQ", image, 1632)
    dt.require(header == HEADER_SIZE and page in (2048, 4096, 8192, 16384, 32768, 65536),
               "unsupported header or page size")
    dt.require(kernel and trees, "missing kernel or tree section")
    cursor = page
    parts = {}
    for name, length in (("kernel", kernel), ("ramdisk", ramdisk), ("second", second),
                         ("recovery_dtbo", recovery), ("dtb", trees)):
        if name == "recovery_dtbo" and length:
            dt.require(offset == cursor, "unexpected recovery DTBO offset")
        parts[name] = {"bytes": length, "offset": cursor if length else None}
        cursor += (length + page - 1) // page * page
        dt.require(cursor <= len(image), "section exceeds image size")
    start = parts["dtb"]["offset"]
    dtb = describe_trees(image[start:start + trees], index)
    return {"header_version": version, "page_bytes": page, "image_bytes": len(image),
            "image_sha256": hashlib.sha256(image).hexdigest(), "trailing_bytes": len(image) - cursor,
            "parts": parts, "dtb": dtb, "flash_authorized": False, "signature_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--dtb-index", type=int, required=True, help="observed boot DTB index")
    parser.add_argument("--partition-kib", type=int, required=True, help="observed partition size in KiB")
    args = parser.parse_args()
    try:
        dt.require(args.image.is_file() and not args.image.is_symlink(), "local regular file required")
        dt.require(0 < args.partition_kib <= MAX_IMAGE // 1024, "invalid capacity or above 128 MiB")
        with args.image.open("rb") as source:
            report = inspect(source.read(args.partition_kib * 1024 + 1), args.dtb_index, args.partition_kib)
    except (ValueError, OSError, struct.error, subprocess.SubprocessError) as error:
        print("Unable to inspect boot image:", error, file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
