#!/usr/bin/env python3
"""Create a private, stable Wi-Fi address on an already provisioned CVJ1 phone."""
import os
from pathlib import Path
import secrets
import stat
import sys


def provision(directory):
    """Publish a complete qcacld table once. Never follow or replace a table."""
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(parent)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError
        address = bytearray(secrets.token_bytes(6))
        address[0] = (address[0] & 0xfc) | 0x02  # local unicast
        data = f"Intf0MacAddress={address.hex().upper()}\nEND\n".encode("ascii")
        pending = ".pending-" + secrets.token_hex(12)
        fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as output:
                os.fchmod(output.fileno(), 0o600)
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            os.link(pending, "wlan_mac.bin", src_dir_fd=parent, dst_dir_fd=parent,
                    follow_symlinks=False)
        finally:
            os.unlink(pending, dir_fd=parent)
        os.fsync(parent)
    finally:
        os.close(parent)


def main():
    directory = Path("/usr/lib/firmware/wlan/qca_cld")
    marker = Path("/etc/r8q-id")
    try:
        if (os.geteuid() != 0 or "-r8q-debian" not in os.uname().release
                or "r8q.target=G780GXXS3CVJ1" not in Path("/proc/cmdline").read_text().split()
                or marker.is_symlink() or not marker.is_file() or not marker.stat().st_size
                or directory.resolve(strict=True) != directory
                or not (directory / "WCNSS_qcom_cfg.ini").is_file()):
            sys.exit("Requires root on the accepted CVJ1 Debian installation.")
        provision(directory)
    except FileExistsError:
        sys.exit("Existing WLAN identity left unchanged.")
    except OSError:
        sys.exit("Could not confirm the private WLAN table. Check the firmware directory.")


if __name__ == "__main__":
    main()
