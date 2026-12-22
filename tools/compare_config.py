#!/usr/bin/env python3
"""Compare allowlisted switches in a saved, locked stock report with one historical defconfig."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

if __package__:
    from .compare_probes import load
    from .phone import CONFIG
else:
    from compare_probes import load
    from phone import CONFIG

ROOT = Path(__file__).resolve().parents[1]
DEFCONFIG = "arch/arm64/configs/vendor/r8q_eur_open_defconfig"


def reference(path, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 << 20:
        raise ValueError("Expected a regular defconfig")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Defconfig digest differs")
    return data.decode().splitlines()


def compare(observed, lines):
    if not isinstance(observed, dict) or set(observed) != set(CONFIG):
        raise ValueError("Expected the same allowlist as the probe")
    source = set(lines)
    matched = 0
    unknown, different = [], []
    for key in CONFIG:
        actual = observed[key]
        if actual not in ("y", "m", "n", None):
            raise ValueError("Unexpected flag")
        flag = "CONFIG_" + key
        values = [v for v in ("y", "m") if flag + "=" + v in source]
        if "# " + flag + " is not set" in source:
            values.append("n")
        if len(values) > 1:
            raise ValueError("Ambiguous defconfig")
        if actual is None or not values:
            unknown.append(key)
        elif actual != values[0]:
            different.append(key)
        else:
            matched += 1
    return {"matching": matched, "different": different, "unknown": unknown,
            "reference": "G780GXXU1AUCB source mirror", "flash_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        pins = (ROOT / "kernel/aucb.sha256").read_text().splitlines()
        digest, = [line.split()[0] for line in pins if line.endswith("  " + DEFCONFIG)]
        lines = reference(ROOT / ".local/sources/aucb-dt" / DEFCONFIG, digest)
        if (args.report.is_symlink() or not args.report.is_file() or
                args.report.stat().st_size > 2 << 20):
            raise ValueError
        data = load(args.report)
        result = compare(data["stock_config"], lines)
    except (KeyError, ValueError, OSError, TypeError):
        sys.exit("A matching locked stock report and the verified historical source are required.")
    print(json.dumps(result, sort_keys=True))
    return 2 if result["unknown"] or result["different"] else 0


if __name__ == "__main__":
    sys.exit(main())
