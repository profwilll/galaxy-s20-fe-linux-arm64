#!/usr/bin/env python3
"""Inventory local Samsung stock packages. Never extract, modify or send them."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile

ROLES = ("BL", "AP", "CP", "CSC")
AP_IMAGES = {"boot.img", "recovery.img", "dtbo.img", "super.img", "vbmeta.img"}
PROTECTED = {"efs", "sec_efs", "persist", "modemst1", "modemst2", "fsg", "fsc", "frp"}
MAX_ENTRIES = 1024
BLOCK = tarfile.BLOCKSIZE


def digest(stream):
    """Check a plain footer or the RBS record seen on G780G OWO CSC."""
    size = stream.seek(0, os.SEEK_END)
    if size < 3 * BLOCK:
        raise ValueError("short input")
    stream.seek(-BLOCK, os.SEEK_END)
    footer = stream.read(BLOCK).rsplit(b"\0", 1)[-1]
    # RBS is covered by MD5 but is outside the tar. Reject arbitrary text,
    # duplicate records, a forged length and unrelated build numbers.
    rbs = re.match(rb"Show the build information\nRBS BUILD_ID:([1-9][0-9]{0,11})\n"
                   rb"original_tar_file_size:([1-9][0-9]{0,15})\n", footer)
    prefix = rbs[0] if rbs else b""
    match = re.fullmatch(rb"([0-9a-fA-F]{32})(?: [ *]([^\r\n\x00]+))?\r?\n?", footer[len(prefix):])
    end = size - len(footer)
    if not match or end % BLOCK:
        raise ValueError("invalid checksum footer")
    if rbs and (int(rbs[2]) != end or not re.fullmatch(
            rb"CSC_OWO_G780G[A-Z0-9]{8,12}_CL[0-9]+_QB" + rbs[1] +
            rb"_REV[0-9]+_user_low_ship_MULTI_CERT\.tar", match[2] or b"")):
        raise ValueError("inconsistent RBS footer")
    stream.seek(0)
    md5 = hashlib.md5(usedforsecurity=False)
    sha = hashlib.sha256()
    while stream.tell() < end:
        chunk = stream.read(min(2**20, end - stream.tell()))
        if not chunk:
            raise ValueError("truncated package")
        md5.update(chunk)
        sha.update(chunk)
    md5.update(prefix)
    sha.update(footer)
    return end, {"sha256": sha.hexdigest(), "bytes": size,
                 "md5_matches": md5.hexdigest() == match[1].decode().lower()}


def entries(stream, end, *, with_offsets=False):
    """Read plain tar headers only. Reject extensions, links and hidden trailing records."""
    stream.seek(0)
    members = {}
    for _ in range(MAX_ENTRIES):
        raw = stream.read(BLOCK)
        if raw == bytes(BLOCK):
            remaining = end - stream.tell()
            if not members or not BLOCK <= remaining <= 2**20 or stream.read(remaining) != bytes(remaining):
                raise ValueError("missing end markers or unsupported trailing data")
            return members
        item = tarfile.TarInfo.frombuf(raw, "ascii", "strict")
        name = item.name.removeprefix("./")
        if any(not re.fullmatch(r"[A-Za-z0-9_.+-]+", part) or part in (".", "..")
               for part in name.split("/")):
            raise ValueError("unsafe path")
        if item.type == tarfile.DIRTYPE and item.size == 0:
            continue
        if item.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or item.size <= 0:
            raise ValueError("unsupported tar member")
        normalized = name.rsplit("/", 1)[-1].lower().removesuffix(".lz4")
        if normalized in members:
            raise ValueError("ambiguous member names")
        members[normalized] = {"name": name, "stored_bytes": item.size}
        if with_offsets:
            members[normalized]["offset"] = stream.tell()
        padded = (item.size + BLOCK - 1) // BLOCK * BLOCK
        if stream.tell() + padded > end - 2 * BLOCK:
            raise ValueError("invalid member size")
        stream.seek(padded, os.SEEK_CUR)
    raise ValueError("too many headers")


@contextmanager
def checked_archive(path, sha):
    """Hold one hashed, plain archive open while readers inspect bounded members."""
    if not re.fullmatch(r"[0-9a-f]{64}", sha) or not path.is_file() or path.is_symlink():
        raise ValueError("expected digest and a regular archive")
    with open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("regular file required")
        end, result = digest(f)
        if result["sha256"] != sha or not result["md5_matches"]:
            raise ValueError("archive digest mismatch")
        yield f, entries(f, end, with_offsets=True)
        after = os.fstat(f.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("archive changed during inspection")


def scan(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("regular files only")
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("regular files only")
        end, result = digest(stream)
        result["members"] = entries(stream, end)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("package changed during inspection")
    return result


def inspect(paths):
    blocks, packages, versions, images = set(), {}, {}, set()
    for path in paths:
        role = path.name.split("_", 1)[0]
        if role not in ROLES or not path.name.endswith(".tar.md5"):
            blocks.add("unknown_package_role_or_suffix")
            continue
        if role in packages:
            blocks.add("duplicate_" + role)
            continue
        models = set(re.findall(r"G78[0-9][A-Z0-9]", path.name.upper()))
        if models != {"G780G"}:
            blocks.add("model_not_confirmed")
        if role in ("AP", "BL"):
            version = re.match(role + r"_(G780G[A-Z0-9]{8,12})[_.]", path.name)
            if not version:
                blocks.add(role + "_version_unclear")
            else:
                versions[role] = version[1]
        try:
            package = scan(path)
        except (OSError, ValueError, tarfile.TarError, OverflowError):
            blocks.add(role + "_invalid_archive")
            continue
        packages[role] = package
        if not package["md5_matches"]:
            blocks.add(role + "_checksum")
        for name in package["members"]:
            if ".pit" in name:
                blocks.add("embedded_pit")
            if name.split(".")[0] in PROTECTED:
                blocks.add("protected_partition")
            if name == "download-list.txt":
                blocks.add("download_list_needs_review")
            if name.startswith("userdata."):
                blocks.add("userdata_image")
            if name in images and not name.endswith(".txt"):
                blocks.add("overlapping_images")
            images.add(name)
    for role in set(ROLES) - packages.keys():
        blocks.add("missing_" + role)
    if len(set(versions.values())) > 1:
        blocks.add("ap_bl_mismatch")
    for image in AP_IMAGES - packages.get("AP", {}).get("members", {}).keys():
        blocks.add("missing_" + image)
    if "vbmeta_samsung.img" not in images:
        blocks.add("missing_vbmeta_samsung.img")
    for role, stems in (("BL", {"abl", "xbl"}), ("CP", {"modem"})):
        found = {name.split(".")[0] for name in packages.get(role, {}).get("members", {})}
        if stems - found:
            blocks.add("incomplete_" + role)
    return {"packages": packages, "versions": versions, "blocks": sorted(blocks),
            "disposition": "stop" if blocks else "manual_review", "flash_authorized": False,
            "restore_validated": False, "unverified": [
                "provenance", "signature", "CSC", "rollback", "hardware", "layout",
                "decompression", "image contents", "restore capability",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path, help="one each of BL, AP, CP, CSC")
    report = inspect(parser.parse_args().archives)
    print(json.dumps(report, sort_keys=True, indent=2))
    return 2 if report["blocks"] else 0


if __name__ == "__main__":
    sys.exit(main())
