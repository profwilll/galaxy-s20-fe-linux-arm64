#!/usr/bin/env python3
"""Check the full set of .deb input bytes, including packages cached locally."""
import argparse
import hashlib
from pathlib import Path
import sys
import tarfile


def packages(tar):
    result = {}
    with tarfile.open(tar, "r:") as archive:
        for member in archive:
            if not member.name.endswith(".deb"):
                continue
            name = Path(member.name).name
            if not member.isfile() or name in result:
                raise ValueError("unexpected or duplicate .deb entry")
            with archive.extractfile(member) as content:
                result[name] = hashlib.file_digest(content, "sha256").hexdigest()
    if not result:
        raise ValueError("no Debian packages found")
    return "".join(f"{result[name]}  {name}\n" for name in sorted(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--print-manifest", action="store_true")
    args = parser.parse_args()
    output = packages(args.archive)
    if args.print_manifest:
        sys.stdout.write(output)
        return 0
    expected = Path(__file__).resolve().parents[1] / "lab/debian.sha256"
    if output != expected.read_text():
        sys.exit("Debian package set differs from the signed snapshot lock")
    print(f"Verified {len(output.splitlines())} Debian packages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
