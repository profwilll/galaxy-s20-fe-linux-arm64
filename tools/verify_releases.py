#!/usr/bin/env python3
"""Compare pinned ARM64 caches with fresh public release metadata and a signed Node.js manifest."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NODE = "node-v22.23.3-linux-arm64.tar.xz"
TAILSCALE = "tailscale_1.104.5_arm64.tgz"
CLIENTS = {"ai-memory-linux-aarch64.tar.gz": ("akitaonrails/ai-memory", "v2.6.0"),
           "supabase_3.1.0_linux_arm64.tar.gz": ("supabase/cli", "v3.1.0")}
NODE_KEY = "5BE8A3F6C8A5C01D106C0AD820B1A390B168D356"
KEYS_REF = "aa9c60e03ede6da1e133786ee621a6083b3a5e71"
KEYS_SHA = "2d5a087531d38843270f5e42961fb930f67f577d9c99028c05afce1c4e2ffe21"


def checksum(text, name):
    matches = re.findall(r"^([a-f0-9]{64})  " + re.escape(name) + r"$", text, re.MULTILINE)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous release entry")
    return matches[0]


def signer(status):
    records = [line.split() for line in status.splitlines() if line.startswith("[GNUPG:] ")]
    valid = [row for row in records if row[1:2] == ["VALIDSIG"]]
    errors = {"BADSIG", "ERRSIG", "REVKEYSIG", "EXPSIG", "EXPKEYSIG", "NO_PUBKEY"}
    if (len(valid) != 1 or len(valid[0]) != 12 or valid[0][2] != NODE_KEY or valid[0][-1] != NODE_KEY
            or any(len(row) < 2 or row[1] in errors for row in records)):
        raise ValueError("unexpected Node.js signing identity or key status")


def asset(data, tag, name):
    if (data.get("tag_name") != tag or data.get("draft") is not False
            or data.get("prerelease") is not False):
        raise ValueError("unexpected public release")
    files = [row for row in data["assets"] if row.get("name") == name]
    if len(files) != 1 or files[0].get("state") != "uploaded":
        raise ValueError("missing or duplicate asset")
    value = files[0].get("digest")
    if not isinstance(value, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
        raise ValueError("no usable GitHub digest")
    return value.removeprefix("sha256:")


def get(url):
    # No local curl config, implicit login or non-HTTPS redirect.
    return subprocess.check_output(
        ["curl", "--disable", "--proto", "=https", "--proto-redir", "=https",
         "--fail", "--silent", "--show-error", "--location", "--retry", "2",
         "--connect-timeout", "20", "--max-time", "60", "--max-filesize", "1048576", url],
        timeout=210)


def node_manifest(tmp):
    ring = tmp / "pubring.kbx"
    keys = get(f"https://raw.githubusercontent.com/nodejs/release-keys/{KEYS_REF}/gpg/pubring.kbx")
    if hashlib.sha256(keys).hexdigest() != KEYS_SHA:
        raise ValueError("unexpected keyring")
    ring.write_bytes(keys)
    sums = tmp / "SHASUMS256.txt"
    signature = tmp / "SHASUMS256.txt.sig"
    for path in (sums, signature):
        path.write_bytes(get("https://nodejs.org/dist/v22.23.3/" + path.name))
    reply = subprocess.run(["gpgv", "--homedir", tmp, "--keyring", ring, "--status-fd", "1",
                            signature, sums], capture_output=True, check=True, text=True, timeout=30)
    signer(reply.stdout)
    return checksum(sums.read_text(), NODE)


def verify():
    manifest = (ROOT / "lab/SHA256SUMS").read_text()
    with tempfile.TemporaryDirectory() as home:
        sources = {NODE: node_manifest(Path(home))}
        sources[TAILSCALE] = get("https://pkgs.tailscale.com/stable/" + TAILSCALE + ".sha256").decode().strip()
        for name, (repo, tag) in CLIENTS.items():
            data = json.loads(get(f"https://api.github.com/repos/{repo}/releases/tags/{tag}"))
            sources[name] = asset(data, tag, name)
    for name, upstream in sources.items():
        path = ROOT / ".local/sources" / name
        if not path.is_file() or path.is_symlink() or upstream != checksum(manifest, name):
            raise ValueError("missing archive or inconsistent upstream digest")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != upstream:
                raise ValueError("local file differs from published metadata")
        print(name, "verified against", "signed release manifest" if name == NODE else "HTTPS metadata")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        verify()
    except (OSError, KeyError, ValueError, AttributeError, TypeError, subprocess.SubprocessError):
        sys.exit("Release verification failed. Check the network, upstream metadata, signing key and local pins.")
