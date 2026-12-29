#!/usr/bin/env python3
"""Create one private WPA2-Personal profile for the handset, never on stdout."""
import argparse
import getpass
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import warnings


def profile(ssid, secret):
    if not 1 <= len(ssid) <= 32 or any(c in ssid for c in (0, 10, 13)):
        raise ValueError
    if re.fullmatch(rb"[0-9A-Fa-f]{64}", secret):
        psk = secret.decode("ascii").lower()
    elif 8 <= len(secret) <= 63 and all(32 <= c <= 126 for c in secret):
        psk = hashlib.pbkdf2_hmac("sha1", secret, ssid, 4096, 32).hex()
    else:
        raise ValueError
    return ("ctrl_interface=/run/wpa_supplicant\nupdate_config=0\n"
            "network={\n"
            f"    ssid={ssid.hex()}\n"
            "    proto=RSN\n    key_mgmt=WPA-PSK\n"
            f"    psk={psk}\n"
            "}\n").encode("ascii")


def save(directory, data):
    """Do not follow links, reuse existing profiles or write to a shared directory."""
    name = "wpa_supplicant-wlan0.conf"
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(parent)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
        except BaseException:
            os.unlink(name, dir_fd=parent)
            raise
    finally:
        os.close(parent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="existing private directory (0700)")
    parser.add_argument("--stdin", action="store_true", help="two lines over a pipe, SSID then passphrase")
    args = parser.parse_args()
    try:
        if args.stdin:
            if sys.stdin.isatty():
                raise ValueError
            ssid, secret, end = sys.stdin.buffer.read(100).split(b"\n")
            if end:
                raise ValueError
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                ssid = getpass.getpass("Network name (hidden): ").encode()
                secret = getpass.getpass("WPA2 passphrase (hidden): ").encode()
        save(args.directory, profile(ssid, secret))
    except (ValueError, OSError, EOFError, getpass.GetPassWarning):
        sys.exit("No new profile. Check private directory, existing file and WPA2 inputs.")


if __name__ == "__main__":
    main()
