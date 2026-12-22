#!/usr/bin/env python3
"""Compare stable fields of two private reports before and after a stock rehearsal."""
import argparse
import json
from pathlib import Path
import sys

FIELDS = ("properties", "partitions", "logical", "stock_config")


def load(path):
    report = json.loads(path.read_text())
    if not (isinstance(report, dict) and report.get("schema") == 1
            and report.get("target_candidate") is True and report.get("flash_authorized") is False):
        raise ValueError
    props = report["properties"]
    if (props["ro.product.model"] != "SM-G780G" or props["ro.boot.flash.locked"] != "1"
            or props["ro.boot.verifiedbootstate"] != "green" or not props["ro.bootloader"]
            or not {"boot", "recovery"}.issubset(report["partitions"])):
        raise ValueError
    if not report["stock_config"] or not report["logical"]:
        raise ValueError
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    paths = parser.parse_args()
    try:
        if paths.before.samefile(paths.after):
            raise ValueError
        before, after = load(paths.before), load(paths.after)
    except (ValueError, OSError, KeyError, TypeError):
        sys.exit("Two separate matching-model locked, green and complete stock reports are required.")
    changed = [k for k in FIELDS if before[k] != after[k]]
    print(json.dumps({"flash_authorized": False, "changed_sections": changed,
                      "consistent": not changed}, sort_keys=True))
    return 2 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
