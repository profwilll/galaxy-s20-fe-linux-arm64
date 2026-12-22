#!/usr/bin/env python3
"""Fetch or stage only the synthetic lab's pinned npm archives and Python wheels."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PINS = ROOT / "lab/native.json"
WHEELS = ROOT / "lab/python.lock"
LIMIT = 64 << 20
LABEL = r"[a-z0-9][a-z0-9-]{0,90}"


def archive(row):
    if not isinstance(row, dict) or set(row) != {"name", "version", "license", "integrity"}:
        raise ValueError("Invalid npm pin")
    if not all(isinstance(s, str) and s for s in row.values()):
        raise ValueError("Invalid pin field")
    name, version, integrity = row["name"], row["version"], row["integrity"]
    if not (re.fullmatch(rf"(?:@{LABEL}/)?{LABEL}", name) and
            re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", version, re.ASCII) and
            re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity)):
        raise ValueError("Invalid npm archive coordinates")
    digest = base64.b64decode(integrity[7:], validate=True)
    if base64.b64encode(digest).decode() != integrity[7:]:
        raise ValueError("Noncanonical digest")
    filename = f"{name.split('/')[-1]}-{version}.tgz"
    return filename, f"https://registry.npmjs.org/{name}/-/{filename}", digest


def manifest():
    groups = json.loads(PINS.read_text())
    if set(groups) != {"a", "b"}:
        raise ValueError("Expected two batches")
    entries = []
    for group in groups.values():
        entries.extend(archive(row) for row in group)
        if not group or len({row["name"] for row in group}) != len(group):
            raise ValueError("Missing or duplicate package")
    if len({item[0] for item in entries}) != len(entries):
        raise ValueError("Conflicting cache names")
    return entries


def wheels(lines):
    """Accept the two-line wheel pin format, without invoking pip on the host."""
    if not lines or len(lines) % 2:
        raise ValueError("Missing wheel URL or requirement")
    entries = []
    names = set()
    for source, requirement in zip(lines[::2], lines[1::2]):
        location = re.fullmatch(
            r"# [A-Za-z0-9.-]+ (https://files\.pythonhosted\.org/packages/"
            r"[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{60}/([A-Za-z0-9_.-]+\.whl))", source)
        spec = re.fullmatch(
            rf"({LABEL})(?:\[(?:binary|standard)\])?==([0-9]+(?:\.[0-9]+)+) --hash=sha256:([a-f0-9]{{64}})",
            requirement, re.ASCII)
        if not location or not spec or spec[1] in names:
            raise ValueError("Expected unique, exact Python requirement and PyPI file URL")
        url, filename = location.groups()
        name, version, digest = spec.groups()
        parts = filename[:-4].split("-")
        if (len(parts) != 5 or parts[0].lower().replace("_", "-") != name or parts[1] != version
                or not all(re.fullmatch(r"manylinux(?:2014|_2_\d+)_aarch64|any", arch)
                           for arch in parts[4].split("."))):
            raise ValueError("Wheel identity, version or target mismatch")
        names.add(name)
        entries.append((filename, url, bytes.fromhex(digest)))
    return entries


def verify(path, digest):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("Expected bounded regular archive")
    if len(digest) not in (32, 64):
        raise ValueError("Unknown digest")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256" if len(digest) == 32 else "sha512").digest() != digest:
            raise ValueError(f"Integrity mismatch for {path.name}")


def fetch(entries, cache):
    folder = ROOT / ".local/sources" / cache
    folder.mkdir(exist_ok=True, parents=True)
    if folder.is_symlink():
        raise ValueError("Expected a project-local cache")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        for name, url, digest in entries:
            dest = folder / name
            if not dest.exists() and not dest.is_symlink():
                stage = Path(tmp) / name
                subprocess.run(["curl", "-q", "--proto", "=https", "--fail", "--silent",
                                "--show-error", "--connect-timeout", "20", "--max-time", "240",
                                "--max-filesize", str(LIMIT), "--retry", "2", "-o", stage, url],
                               check=True)
                verify(stage, digest)
                stage.replace(dest)
            verify(dest, digest)
            print(name, "OK", flush=True)


def stage(destination, entries, cache, lock):
    if ROOT != Path("/repo") or not destination.resolve().is_relative_to("/work"):
        raise ValueError("Staging requires the isolated builder")
    destination.mkdir(mode=0o755, parents=True)
    for name, _, digest in entries:
        src = Path("/sources") / cache / name
        verify(src, digest)
        dst = destination / name
        shutil.copyfile(src, dst)
        dst.chmod(0o644)
        verify(dst, digest)
    shutil.copyfile(lock, destination / lock.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--fetch", action="store_true")
    choice.add_argument("--stage", type=Path)
    parser.add_argument("--python", action="store_true", help="stage Python wheels instead of npm packages")
    args = parser.parse_args()
    cache, lock = ("wheels", WHEELS) if args.python else ("native", PINS)
    entries = wheels(lock.read_text().splitlines()) if args.python else manifest()
    if args.fetch:
        os.umask(0o077)
        fetch(entries, cache)
    else:
        stage(args.stage, entries, cache, lock)


if __name__ == "__main__":
    main()
