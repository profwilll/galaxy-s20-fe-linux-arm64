#!/usr/bin/env python3
"""Stop our own QEMU process with a transaction pending on a disposable ext4 copy."""
import hashlib
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

import acceptance
import vm

FLAGS = "r8q.lab r8q.interrupt_test systemd.show_status=0"
PROGRAM = "python3 .transaction-test/transaction"


def disposable(image):
    if (not image.is_file() or image.is_symlink() or image.parent.resolve() != vm.WORK or
            image.suffix != ".ext4" or image.stat().st_nlink != 1 or image.samefile(vm.BASE)):
        raise RuntimeError("A dedicated local VM disk copy is required")


def record(value):
    match = re.fullmatch(r"([0-9a-f]{32}) ([0-9]{5,7})", value)
    if not match or int(match[2]) <= 65536:
        raise RuntimeError(f"Unexpected transaction evidence ({len(value)} characters)")
    return match[1], int(match[2])


def compare_fixture(client, digest, *, before):
    stable = ".transaction-test/transaction"
    transient = ".transaction-test/control"
    if client.shell("sha256sum " + stable) != f"{digest}  {stable}":
        raise RuntimeError("Synchronized transaction helper was lost")
    result = client.shell(f"if test -f {transient}; then sha256sum {transient}; "
                          f"stat -c %s {transient}; else echo missing; fi")
    if before:
        if not result.startswith(digest + "  " + transient + "\n"):
            raise RuntimeError("Control file was not identical at startup")
        return
    if result == "missing":
        status = "missing"
    else:
        checksum, size = result.splitlines()
        if not size.isdigit():
            raise RuntimeError("Invalid control length")
        same = checksum == f"{digest}  {transient}"
        status = f"size={size} identical={int(same)}"
    print(f"R8Q_SYNCED_HELPER_OK unflushed_control={status}", flush=True)


def boot(client, proc):
    client.wait_boot(proc)
    vm.verify_board_release(client.shell("uname -r"))
    client.check_services()
    client.checkpoint()


def exercise(directory):
    with vm.copy_disk(vm.BASE) as image:
        disposable(image)
        vm.check_disk(image)
        vm.audit_base(image)
        client = acceptance.Client(directory, image)
        acceptance.profile(image, client.key, "base", board=True)
        client.pin_host()
        with vm.machine(vm.WORK / "interrupt-live.log", FLAGS, root=image, ssh=True,
                        kernel=vm.BOARD_KERNEL) as proc:
            boot(client, proc)
            client.check_auth()
            fixture = (Path(__file__).with_name("guest") / "transaction").read_text()
            digest = hashlib.sha256(fixture.encode()).hexdigest()
            client.shell("umask 077; mkdir .transaction-test; cat >.transaction-test/transaction; "
                         "sync .transaction-test/transaction .transaction-test .; "
                         "cat .transaction-test/transaction >.transaction-test/control",
                         input_text=fixture)
            compare_fixture(client, digest, before=True)
            client.shell("tmux -L cut new-session -d -s live 'exec " + PROGRAM + " hold'; "
                         "for i in $(seq 1 90); do tmux -L cut has-session -t live; "
                         "test ! -s interruption/ready || break; sleep 1; done; "
                         "test -s interruption/ready")
            expected = record(client.shell(PROGRAM + " observe"))
            print(f"R8Q_WAL_PENDING bytes={expected[1]}", flush=True)
            # SIGKILL only this child object. No device pass-through, external PID or disk argument.
            disposable(image)
            if proc.poll() is not None:
                raise RuntimeError("Guest exited before the interruption")
            proc.kill()
            if proc.wait(timeout=30) != -signal.SIGKILL:
                raise RuntimeError("Unexpected QEMU exit")
        vm.check_disk(image, interrupted=True)
        print("R8Q_EXT4_NEEDS_RECOVERY", flush=True)
        with vm.machine(vm.WORK / "interrupt-replay.log", FLAGS, root=image, ssh=True,
                        kernel=vm.BOARD_KERNEL) as proc:
            # Same host key, different boot ID and forward progress from the canary.
            boot(client, proc)
            # Never execute the comparison file written without an explicit sync.
            compare_fixture(client, digest, before=False)
            if record(client.shell(PROGRAM + " resume")) != expected:
                raise RuntimeError("Committed data or WAL length changed")
            print("R8Q_WAL_RESUMED", flush=True)
            client.shell("journalctl -b -1 -u r8q-job@canary --no-pager -o cat | grep -q R8Q_JOB_OK")
            print("R8Q_PREVIOUS_JOB_LOG", flush=True)
            client.shell("systemctl is-active --quiet r8q-lab-end.path; touch finish-lab")
            if proc.wait(timeout=300) != 0:
                raise RuntimeError("Recovery guest did not power down")
        vm.check_disk(image)
    print("R8Q_INTERRUPTION_ACCEPTED", flush=True)


def main():
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as path:
            exercise(Path(path))
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
