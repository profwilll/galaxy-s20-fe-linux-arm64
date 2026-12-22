#!/usr/bin/env python3
"""Map an observed DTBO index to metadata in one private uncompressed Android image."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

MAX_IMAGE = 64 << 20
ROW = struct.Struct(">8I")
MAGIC = 0xD7B7AB1E
FDT = 0xD00DFEED


def require(test, reason):
    if not test:
        raise ValueError(reason)


def board_cells(blob):
    def fdtget(*args):
        return subprocess.run(["fdtget", *args], input=blob, timeout=10, capture_output=True)
    props = fdtget("-p", "-", "/")
    require(props.returncode == 0, "invalid flattened tree")
    if b"qcom,board-id" not in props.stdout.splitlines():
        return None
    cells = fdtget("-t", "u", "-", "/", "qcom,board-id")
    require(cells.returncode == 0, "invalid qcom,board-id")
    values = [int(v) for v in cells.stdout.split()]
    require(0 < len(values) <= 32 and len(values) % 2 == 0, "unexpected board ID cells")
    return values


def inspect(image, selected):
    require(ROW.size <= len(image) <= MAX_IMAGE, "expected a raw DTBO image up to 64 MiB")
    magic, size, header, stride, count, first, page, version = ROW.unpack_from(image)
    require(magic == MAGIC and version == 0, "only Android DT table version 0 is supported")
    require(header == ROW.size == stride and first >= header and 0 < count <= 256,
            "unsupported DTBO header")
    end = first + stride * count
    require(end <= size <= len(image) and 0 <= selected < count, "invalid index or truncated table")
    result = {}
    for index in range(count):
        length, offset, identifier, revision, *_ = ROW.unpack_from(image, first + index * stride)
        require(offset >= end and length >= 40 and offset + length <= size, "entry outside the table")
        magic, fdt_size = struct.unpack_from(">2I", image, offset)
        require(magic == FDT and 40 <= fdt_size <= length, "unsupported tree format or length")
        if index == selected:
            blob = image[offset:offset+fdt_size]
            result = {"index": index, "header_id": identifier, "header_rev": revision,
                      "tree_offset": offset, "tree_bytes": fdt_size,
                      "board_id_cells": board_cells(blob), "tree_sha256": hashlib.sha256(blob).hexdigest()}
    return {"flash_authorized": False, "image_sha256": hashlib.sha256(image).hexdigest(),
            "entries": count, "page_bytes": page, "selected": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--index", type=int, required=True)
    args = parser.parse_args()
    try:
        require(args.image.is_file() and not args.image.is_symlink(), "local regular file required")
        with args.image.open("rb") as source:
            report = inspect(source.read(MAX_IMAGE + 1), args.index)
    except (ValueError, OSError, struct.error, subprocess.SubprocessError) as error:
        print("Unable to inspect DTBO:", error, file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
