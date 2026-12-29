#!/usr/bin/env python3
"""Read two private phone.py probes across an OEM permission change or factory reset."""
import argparse
import json
from pathlib import Path
import re
import sys

import compare_probes


IDENTITY = {
    "ro.product.model": "SM-G780G", "ro.product.vendor.model": "SM-G780G",
    "ro.boot.em.model": "SM-G780G", "ro.product.device": "r8q",
    "ro.product.name": "r8qxx", "ro.soc.model": "SM8250", "ro.board.platform": "kona",
    "ro.multisim.simslotcount": "2", "persist.radio.multisim.config": "dsds",
}
LAYOUT = ("boot", "recovery", "dtbo", "vbmeta", "vbmeta_samsung", "super", "userdata")
FIELDS = ("ro.boot.flash.locked", "ro.boot.vbmeta.device_state", "ro.boot.verifiedbootstate")


def validate(report):
    props = report["properties"]
    build = props["ro.bootloader"]
    if (report["schema"] != 1 or report["flash_authorized"] is not False
            or report["target_candidate"] is not True or report["model_mismatches"] != []
            or any(props[k] != v for k, v in IDENTITY.items())
            or report["observations"]["arch"] != "aarch64"
            or not re.fullmatch(r"G780G[A-Z0-9]{8,12}", build) or props["ro.build.PDA"] != build
            or props.get("ro.boot.slot_suffix") or props.get("ro.build.ab_update") == "true"
            or props["sys.oem_unlock_allowed"] not in ("0", "1")):
        raise ValueError
    parts = report["partitions"]
    if (len({parts[k]["block"] for k in LAYOUT}) != len(LAYOUT)
            or any(not re.fullmatch(r"sd[a-z][1-9][0-9]*", parts[k]["block"])
                   or type(parts[k]["kib"]) is not int or parts[k]["kib"] <= 0 for k in LAYOUT)):
        raise ValueError
    return props


def compare(before, after):
    first, last = validate(before), validate(after)
    stable = (*IDENTITY, "ro.bootloader", "ro.boot.revision", "ro.boot.dtb_idx", "ro.boot.dtbo_idx",
              "ro.csc.sales_code", "ro.build.version.security_patch")
    if (tuple(first[k] for k in FIELDS) != ("1", "locked", "green")
            or any(not first[k] or first[k] != last[k] for k in stable)
            or any(before[k] != after[k] for k in ("partitions", "logical", "stock_config"))):
        raise ValueError
    states = {("1", "locked", "green"): "locked", ("0", "unlocked", "orange"): "unlocked"}
    state = states.get(tuple(last[k] for k in FIELDS), "inconsistent_or_unknown")
    return {"bootloader": state, "oem_permission": last["sys.oem_unlock_allowed"] == "1",
            "warranty_bit_changed": first.get("ro.boot.warranty_bit") != last.get("ro.boot.warranty_bit"),
            "wifi_associated": after["observations"].get("wifi") == "associated",
            "kg_or_frp_verified": False, "flash_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("locked", type=Path)
    parser.add_argument("current", type=Path)
    args = parser.parse_args()
    try:
        if (args.locked.samefile(args.current) or
                any(f.is_symlink() or not f.is_file() or f.stat().st_size > 1 << 20
                    for f in (args.locked, args.current))):
            raise ValueError
        result = compare(compare_probes.load(args.locked), json.loads(args.current.read_text()))
    except (KeyError, TypeError, ValueError, OSError, RecursionError, AttributeError):
        sys.exit("Cannot compare these probes. Check identity, release, layout and stock readings.")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["bootloader"] == "unlocked" and result["oem_permission"] else 2


if __name__ == "__main__":
    sys.exit(main())
