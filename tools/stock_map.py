#!/usr/bin/env python3
"""Compare the DTB and DTBO selected in one private SM-G780G release with the lab tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import inspect_boot as boot
import inspect_dtbo as dt
import memory_map as mm


def bounded(path, capacity, limit):
    dt.require(0 < capacity * 1024 <= limit and path.is_file() and not path.is_symlink(),
               "invalid partition capacity or non-regular input")
    with path.open("rb") as data:
        image = data.read(capacity * 1024 + 1)
    dt.require(len(image) <= capacity * 1024, "image exceeds supplied partition")
    return image


def save_selected(path, image, selected, section=0):
    start = section + selected["tree_offset"]
    blob = image[start:start + selected["tree_bytes"]]
    dt.require(hashlib.sha256(blob).hexdigest() == selected["tree_sha256"], "selection mismatch")
    path.write_bytes(blob)


def read_cells(path):
    return subprocess.check_output(["fdtget", "-t", "u", path, "/", "qcom,msm-id"],
                                   text=True, timeout=10, stderr=subprocess.PIPE).strip()


def compare(args):
    image = bounded(args.boot, args.boot_kib, boot.MAX_IMAGE)
    overlays = bounded(args.dtbo, args.dtbo_kib, dt.MAX_IMAGE)
    return compare_images(args, image, overlays)


def compare_images(args, image, overlays):
    header = boot.inspect(image, args.dtb_index, args.boot_kib)
    table = dt.inspect(overlays, args.dtbo_index)
    board = table["selected"]["board_id_cells"]
    dt.require(board and len(board) == 2 and board[0] == 8, "unreviewed overlay ID family")
    headless = mm.read(args.mainline)
    compatible = subprocess.check_output(["fdtget", args.mainline, "/", "compatible"],
                                         text=True, timeout=10, stderr=subprocess.PIPE)
    dt.require(compatible.strip() == "samsung,r8q qcom,sm8250", "unexpected comparison tree")
    with tempfile.TemporaryDirectory(dir="/tmp") as scratch:
        files = Path(scratch)
        base, overlay, out = files / "base.dtb", files / "overlay.dtbo", files / "merged.dtb"
        save_selected(base, image, header["dtb"]["selected"], header["parts"]["dtb"]["offset"])
        save_selected(overlay, overlays, table["selected"])
        dt.require(read_cells(base) == "356 131073", "unreviewed SoC or revision")
        children = subprocess.check_output(["fdtget", "-l", overlay, "/"], text=True,
                                           timeout=10, stderr=subprocess.PIPE).splitlines()
        dt.require(any(name.startswith("fragment@") for name in children), "expected an overlay fragment")
        subprocess.run(["nice", "-n", "14", "fdtoverlay", "-i", base, "-o", out, overlay],
                       check=True, timeout=180, capture_output=True)
        dt.require(read_cells(out) == "356 131073", "inconsistent SoC after merge")
        merged = mm.read(out)
    return {"boot": header, "overlay": table, "merged_sha256": merged["sha256"],
            "mainline_sha256": headless["sha256"], "differences": mm.compare(headless, merged),
            "fixed_entries": len(merged["fixed"]), "dynamic_requests": len(merged["dynamic"]),
            "skipped_count": len(merged["skipped"]), "flash_authorized": False,
            "signature_verified": False, "bootloader_handoff_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("boot", "dtbo", "mainline"):
        parser.add_argument(name, type=Path)
    for opt in ("dtb-index", "dtbo-index", "boot-kib", "dtbo-kib"):
        parser.add_argument("--" + opt, type=int, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        report = compare(args)
    except (ValueError, OSError, struct.error, subprocess.SubprocessError):
        # Do not disclose OEM strings, console text, local paths or overlay contents.
        print("Cannot compare these selections. Review the inputs, format, IDs and merge.", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
