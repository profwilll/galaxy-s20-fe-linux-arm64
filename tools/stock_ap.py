#!/usr/bin/env python3
"""Compare the two DT inputs directly from a private Samsung AP package, without unpacking it."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tarfile

import inspect_stock as stock
import stock_map
from inspect_dtbo import require

SIZE = c.c_size_t
PTR = c.c_void_p
N = c.POINTER(SIZE)


def decompress(data, capacity):
    """Accept exactly one complete standard LZ4 frame using liblz4's bounded API."""
    require(0 < capacity <= stock_map.boot.MAX_IMAGE, "invalid maximum output")
    require(data.startswith(b"\x04\x22\x4d\x18"), "expected a standard frame")
    lib = c.CDLL("liblz4.so.1")
    lib.LZ4F_getVersion.argtypes = ()
    lib.LZ4F_getVersion.restype = c.c_uint
    lib.LZ4F_createDecompressionContext.argtypes = (c.POINTER(PTR), c.c_uint)
    lib.LZ4F_createDecompressionContext.restype = SIZE
    lib.LZ4F_freeDecompressionContext.argtypes = (PTR,)
    lib.LZ4F_freeDecompressionContext.restype = SIZE
    lib.LZ4F_decompress.argtypes = (PTR, PTR, N, c.c_char_p, N, PTR)
    lib.LZ4F_decompress.restype = SIZE
    ctx = PTR()
    status = lib.LZ4F_createDecompressionContext(c.byref(ctx), lib.LZ4F_getVersion())
    require(status == 0 and ctx.value, "unable to allocate frame context")
    try:
        # The caller provides a hard partition bound. Never allocate from a frame header.
        buf = c.create_string_buffer(capacity + 1)
        produced, consumed = SIZE(len(buf)), SIZE(len(data))
        hint = lib.LZ4F_decompress(ctx, buf, c.byref(produced), data, c.byref(consumed), None)
        # Both an error and a request for more data give a non-zero return value.
        require(hint == 0 and consumed.value == len(data) and 0 < produced.value <= capacity,
                "invalid, multiple, truncated or oversized frames")
        return buf[:produced.value]
    finally:
        lib.LZ4F_freeDecompressionContext(ctx)


def member(stream, entry, name, capacity):
    compressed = entry["name"] == name + ".lz4"
    require(compressed or entry["name"] == name, "unexpected location or case")
    size = entry["stored_bytes"]
    require(0 < size <= capacity + ((1 << 20) if compressed else 0), "member too large")
    stream.seek(entry["offset"])
    data = stream.read(size)
    require(len(data) == size, "truncated member")
    return decompress(data, capacity) if compressed else data


def load(path, sha, build, boot_kib, dtbo_kib):
    """Select only regular boot and DTBO entries in the same hashed file descriptor."""
    require(re.fullmatch(r"G780G[A-Z0-9]{8,12}", build) and path.name.startswith("AP_" + build + "_")
            and path.name.endswith(".tar.md5")
            and set(re.findall(r"G78[0-9][A-Z0-9]", path.name.upper())) == {"G780G"},
            "unreviewed model or release")
    require(re.fullmatch(r"[0-9a-f]{64}", sha), "invalid expected SHA-256")
    require(0 < boot_kib * 1024 <= stock_map.boot.MAX_IMAGE and
            0 < dtbo_kib * 1024 <= stock_map.dt.MAX_IMAGE, "invalid capacities")
    require(path.is_file() and not path.is_symlink(), "regular AP file required")
    with open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
        before = os.fstat(f.fileno())
        require(stat.S_ISREG(before.st_mode), "regular AP file required")
        end, result = stock.digest(f)
        require(result["sha256"] == sha and result["md5_matches"], "AP digest mismatch")
        files = stock.entries(f, end, with_offsets=True)
        require(stock.AP_IMAGES.issubset(files), "incomplete AP")
        kernel = member(f, files["boot.img"], "boot.img", boot_kib * 1024)
        overlays = member(f, files["dtbo.img"], "dtbo.img", dtbo_kib * 1024)
        after = os.fstat(f.fileno())
        require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "changed AP package")
    return kernel, overlays


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ap", type=Path)
    parser.add_argument("mainline", type=Path)
    parser.add_argument("--sha256", required=True, help="expected SHA-256 of the whole AP file")
    parser.add_argument("--build", required=True, help="expected stock AP release, including G780G")
    for opt in ("dtb-index", "dtbo-index", "boot-kib", "dtbo-kib"):
        parser.add_argument("--" + opt, type=int, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        kernel, table = load(args.ap, args.sha256, args.build, args.boot_kib, args.dtbo_kib)
        report = stock_map.compare_images(args, kernel, table)
    except (OSError, ValueError, OverflowError, AttributeError, struct.error,
            subprocess.SubprocessError, tarfile.TarError):
        print("Cannot compare AP. Check the release, digest, format, limits and DT selection.", file=sys.stderr)
        return 2
    report["ap"] = {"expected_sha256_matched": True, "md5_matches": True,
                    "full_kit_validated": False, "build": args.build}
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
