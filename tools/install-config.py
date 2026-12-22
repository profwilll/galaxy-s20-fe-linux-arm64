#!/usr/bin/env python3
"""Create a new staging directory containing only public guest configuration."""
from pathlib import Path
import os
import shutil
import sys

ETC = Path(__file__).resolve().parents[1] / "config/etc"
PUBLIC = (
    "ssh/sshd_config.d/00-r8q.conf",
    "systemd/journald.conf.d/60-r8q.conf",
    "systemd/network/20-r8q-usb.network",
    "systemd/network/30-r8q-wifi.network",
    "systemd/pstore.conf.d/60-r8q.conf",
    "systemd/system/r8q-health.service",
    "systemd/system/r8q-health.timer",
    "systemd/system/r8q-job@.service",
)


def install(dest):
    for path in PUBLIC:
        source = ETC / path
        if not source.is_file() or source.resolve() != source:
            sys.exit(f"Missing or redirected file: {path}")
    os.umask(0o022)
    dest.mkdir()
    for path in PUBLIC:
        target = dest / path
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ETC / path, target)
        target.chmod(0o644)


if __name__ == "__main__":
    install(Path(sys.argv[1]))
