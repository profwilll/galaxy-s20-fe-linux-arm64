#!/usr/bin/env python3
"""Reduce repeated debootstrap dependency scans in an offline emulated guest."""
from pathlib import Path
import re
import sys


def subset(index, lock):
    pins = {}
    for entry in lock.read_text().splitlines():
        digest, filename = entry.split()
        # apt cache filenames include URL-escaped epochs, pool/ filenames do not.
        package = filename.removesuffix(".deb").split("_", 1)[0].encode()
        if package in pins or not re.fullmatch(r"[0-9a-f]{64}", digest):
            sys.exit("Duplicate or malformed Debian package pin")
        pins[package] = digest.encode()
    selected = {}
    for stanza in index.read_bytes().split(b"\n\n"):
        package = stanza.partition(b"\n")[0].removeprefix(b"Package: ")
        if package not in pins:
            continue
        hashes = re.findall(rb"^SHA256: (\w+)$", stanza, re.M)
        if hashes != [pins[package]] or package in selected:
            sys.exit("Duplicate or unverified Debian index entry")
        selected[package] = stanza + b"\n\n"
    if not pins or pins.keys() != selected.keys():
        sys.exit("Incomplete package selection in the Debian index")
    return b"".join(selected.values())


if __name__ == "__main__":
    sys.stdout.buffer.write(subset(Path(sys.argv[1]), Path(sys.argv[2])))
