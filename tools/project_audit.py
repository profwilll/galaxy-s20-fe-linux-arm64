#!/usr/bin/env python3
"""Review top-level project metadata for Debian ARM64. Never run project code."""
import argparse
import json
import os
from pathlib import Path
import stat
import tomllib

LIMIT = 8 << 20
TARGET = {"os": "linux", "cpu": "arm64", "libc": "glibc"}
MARKERS = (".venv", "requirements.txt", "uv.lock", "poetry.lock", "gradlew", "android",
           "supabase", ".vercel", "compose.yaml", "node_modules", "npm-shrinkwrap.json")
DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY


def mapping(value):
    if not isinstance(value, dict):
        raise ValueError("expected object")
    return value


def unique(pairs):
    keys = dict(pairs)
    if len(keys) != len(pairs):
        raise ValueError("duplicate key")
    return keys


def present(directory, name):
    try:
        item = os.stat(name, dir_fd=directory, follow_symlinks=False)
        return stat.S_ISDIR(item.st_mode) or stat.S_ISREG(item.st_mode)
    except FileNotFoundError:
        return False


def inspect(directory, name, parse):
    try:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT:
            return "review", {}
        flags = os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as file:
            if not os.path.samestat(info, os.fstat(file.fileno())):
                return "review", {}
            data = file.read(LIMIT + 1)
        if len(data) > LIMIT:
            return "review", {}
        raw = data.decode("utf-8-sig")
        item = tomllib.loads(raw) if name.endswith(".toml") else json.loads(raw, object_pairs_hook=unique)
        return "parsed", parse(mapping(item))
    except FileNotFoundError:
        return "missing", {}
    except (OSError, ValueError, RecursionError, OverflowError):
        return "review", {}


def match(target, values):
    """One npm-install-checks checkList dimension, without engine resolution."""
    if values is None:
        return True
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError("malformed platform selector")
    positive = [v for v in values if not v.startswith("!")]
    return (values == ["any"] or
            ("!" + target not in values and (not positive or target in positive)))


def compatible(row):
    matches = [match(target, row.get(key)) for key, target in TARGET.items()]
    return all(matches)


def package(data):
    scripts = mapping(data.get("scripts", {}))
    return {"root_excluded": not compatible(data),
            "root_install_script": any(k in scripts for k in ("preinstall", "install", "postinstall")),
            "node_range": "node" in mapping(data.get("engines", {})),
            "workspaces": "workspaces" in data}


def lockfile(data):
    version = data.get("lockfileVersion")
    packages = mapping(data.get("packages"))
    if type(version) is not int or version not in (2, 3) or "" not in packages:
        raise ValueError("unsupported lock format")
    mapping(packages[""])
    counts = dict(version=version, entries=len(packages) - 1, mentions_arm64=0, constrained=0,
                  excluded_optional=0, excluded_other=0, install_scripts=0, links=0)
    for location, item in packages.items():
        if not location:
            continue
        mapping(item)
        for key in ("optional", "hasInstallScript", "link"):
            if type(item.get(key, False)) is not bool:
                raise ValueError("malformed flag")
        if not compatible(item):
            counts["excluded_optional" if item.get("optional") else "excluded_other"] += 1
        cpu = item.get("cpu") or []
        counts["mentions_arm64"] += "arm64" in ([cpu] if isinstance(cpu, str) else cpu)
        counts["constrained"] += any(k in item for k in TARGET)
        counts["install_scripts"] += item.get("hasInstallScript", False)
        counts["links"] += item.get("link", False)
    return counts


def python_project(data):
    project = mapping(data.get("project", {}))
    deps = project.get("dependencies")
    if deps is not None and (not isinstance(deps, list) or any(not isinstance(x, str) for x in deps)):
        raise ValueError("invalid dependency list")
    return {"dependencies": len(deps) if deps is not None else None,
            "requires_python": "requires-python" in project, "build_system": "build-system" in data,
            "dynamic": bool(project.get("dynamic"))}


def project(directory):
    row = {"markers": [key for key in MARKERS if present(directory, key)]}
    manifest, root = inspect(directory, "package.json", package)
    lock, npm = inspect(directory, "package-lock.json", lockfile)
    if (manifest, lock) != ("missing", "missing"):
        row["npm"] = dict(root, manifest=manifest, lock=lock, **npm)
    pyproject, python = inspect(directory, "pyproject.toml", python_project)
    if pyproject != "missing":
        row["python"] = dict(python, manifest=pyproject)
    return row


def inventory(path, *, names=False):
    skip = Path(__file__).resolve().parents[1].stat()
    rows = []
    with os.scandir(path) as entries:
        children = sorted(e.name for e in entries if e.is_dir(follow_symlinks=False))
    for name in children:
        fd = os.open(path / name, DIRECTORY)
        try:
            if os.path.samestat(os.fstat(fd), skip) or not present(fd, ".git"):
                continue
            row = project(fd)
            row["number"] = len(rows) + 1
            if names:
                row["name"] = name
            rows.append(row)
        finally:
            os.close(fd)
    return {"schema": 1, "target": TARGET, "projects": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects", type=Path, required=True, help="parent of local Git folders")
    parser.add_argument("--names", action="store_true", help="include private folder names locally")
    args = parser.parse_args()
    try:
        output = inventory(args.projects, names=args.names)
    except OSError:
        parser.error("project directories inaccessible or changed during inspection")
    print(json.dumps(output, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
