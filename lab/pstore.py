#!/usr/bin/env python3
"""Check ramoops after one deliberately failed init in a diskless QEMU guest."""
import os
import re
import subprocess
import sys
import time

import vm


def verify(log):
    pattern = (r"R8Q_PSTORE_START.*R8Q_VM_EXIT_INIT.*Kernel panic - not syncing: "
               r"Attempted to kill init! exitcode=0x00000700.*R8Q_PSTORE_START.*"
               r"R8Q_PREVIOUS_PANIC_FOUND.*R8Q_PREVIOUS_CONSOLE_FOUND.*R8Q_PSTORE_RECOVERED")
    if (log.count("R8Q_PSTORE_START") != 2 or log.count("Kernel panic") != 1
            or not re.search(pattern, log, re.S)):
        raise RuntimeError("Missing or unexpected QEMU crash evidence. Inspect pstore.log")


def parameters(*, timer_reset=False):
    # Mirror only the size fields. The phone address is outside this VM.
    dtb = vm.WORK / "kernel/sm8250-samsung-r8q-headless.dtb"

    def field(key):
        value = subprocess.check_output(
            ["fdtget", "-t", "u", dtb, "/reserved-memory/ramoops@9fa00000", key], text=True)
        return [int(v) for v in value.split()]

    if field("reg")[2:] != [0, 1 << 20] or vm.EARLY_MIB != 896:
        raise RuntimeError("Recheck the QEMU memory layout")
    # QEMU virt RAM begins at 0x40000000. Keep the final MiB out of normal RAM.
    flags = "r8q.timer_reset i6300esb.heartbeat=8" if timer_reset else "r8q.pstore_test panic=2"
    cmd = (f"rdinit=/init {flags} mem=895M "
           "ramoops.mem_address=0x77f00000 ramoops.mem_size=0x100000")
    for prop in ("record-size", "console-size", "pmsg-size", "ftrace-size"):
        cmd += " ramoops." + prop.replace("-", "_") + "=" + str(field(prop)[0])
    return cmd


def run():
    os.umask(0o077)
    log = vm.WORK / "pstore.log"
    with vm.machine(log, parameters(), reboot=True, initrd=vm.WORK / "pstore.cpio.gz") as guest:
        deadline = time.monotonic() + 180
        while guest.poll() is None:
            if log.read_bytes().count(b"R8Q_PSTORE_START") > 2 or time.monotonic() > deadline:
                raise RuntimeError("Stopping unintended reboot loop or stalled guest")
            time.sleep(1)
        if guest.returncode:
            raise RuntimeError("QEMU exited abnormally")
    verify(log.read_text(errors="replace"))
    print("R8Q_PSTORE_TEST_OK")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
