#!/usr/bin/env python3
"""Lose the first lab disk and resume the synthetic project on an independently provisioned VM."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import acceptance
import vm

PROGRAM = "/usr/local/libexec/r8q-lab-restore"


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


@contextmanager
def fresh(directory, phase, old=None):
    keys = directory / phase
    keys.mkdir(mode=0o700)
    with vm.copy_disk(vm.BASE) as image:
        vm.check_disk(image)
        vm.audit_base(image)
        client = acceptance.Client(keys, image)
        acceptance.profile(image, client.key, "restore")
        client.pin_host()
        if old:
            require(old.known.read_bytes() != client.known.read_bytes(), "Reused host key")
            # The source VM's operator key must fail on its replacement.
            client.invalid = old.key
        flags = "r8q.lab r8q.restore_test systemd.show_status=0"
        with vm.machine(vm.WORK / f"restore-{phase}.log", flags, root=image, ssh=True) as proc:
            client.wait_boot(proc)
            client.check_auth()
            client.check_services()
            client.checkpoint()
            client.shell("test ! -e recovered")
            if old:
                require(client.boot != old.boot, "New installation did not change boot ID")
                print("R8Q_NEW_IDENTITY_OK", flush=True)
            yield client
            client.shell("systemctl is-active --quiet r8q-lab-end.path; touch finish-lab")
            require(proc.wait(timeout=300) == 0, "Guest did not power down")
        vm.check_disk(image)


def exercise(directory):
    with fresh(directory, "source") as source:
        saved = source.request(PROGRAM + " export", timeout=360)
        data = saved.stdout
        require(saved.returncode == 0 and data.isascii() and 1 < len(data) < 1 << 20, "Export failed")
        archive = directory / "snapshot.json"
        digest = hashlib.sha256(data.encode("ascii")).hexdigest()
        with archive.open("x", encoding="ascii") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        print(f"R8Q_SNAPSHOT_OK bytes={len(data)}", flush=True)
    require(not source.image.exists(), "Source disk copy still present")
    print("R8Q_SOURCE_DISK_GONE", flush=True)
    with fresh(directory, "replacement", old=source) as target:
        payload = archive.read_text(encoding="ascii")
        require(hashlib.sha256(payload.encode("ascii")).hexdigest() == digest, "Controller copy changed")
        command = PROGRAM + " import " + digest
        refused = target.request(command, input_text=payload[:-1])
        require(refused.returncode == 3 and refused.stdout.strip() == "R8Q_DAMAGED_BACKUP_REFUSED",
                "Missing explicit refusal of truncated transfer")
        target.shell("test ! -e recovered")
        print("R8Q_DAMAGED_BACKUP_REFUSED", flush=True)
        result = target.request(command, input_text=payload, timeout=420)
        require(result.returncode == 0 and result.stdout.strip() == "R8Q_RESTORE_COMMITTED",
                "Incomplete or inconsistent restoration")
        verified = target.shell(PROGRAM + " confirm", timeout=240)
        require(verified == "R8Q_RESTORE_VERIFIED", "Restored result was not durable")
        print(verified, flush=True)
    require(not target.image.exists(), "Replacement disk copy still present")


def main():
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            exercise(Path(tmp))
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    print("R8Q_RESTORE_ACCEPTED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
