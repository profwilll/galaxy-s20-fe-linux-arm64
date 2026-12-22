#!/usr/bin/env python3
"""Exercise development packages or supervised recovery on an isolated ARM64 installation."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import acceptance
import vm


def exercise(directory, mode):
    if mode == "watchdog":
        command = "/etc/r8q/jobs/watchdog check"
        markers = ["R8Q_WATCHDOG_RECOVERED", "R8Q_SPACE_RECOVERED", "R8Q_RESTART_LIMIT"]
    elif mode == "python":
        command = "python3 -I /opt/r8q-python/python-check install"
        markers = ["R8Q_PIP_OK", "R8Q_PYTHON_EXTENSIONS_OK", "R8Q_API_REQUESTS_OK", "R8Q_API_RESTART_OK"]
    else:
        command = "node /opt/r8q-native/native-check.cjs"
        markers = ["R8Q_NPM_CI_A", "R8Q_NATIVE_A", "R8Q_NPM_CI_B", "R8Q_NATIVE_B"]
    with vm.copy_disk(vm.BASE) as image:
        vm.check_disk(image)
        vm.audit_base(image)
        client = acceptance.Client(directory, image)
        acceptance.profile(image, client.key, mode, board=True)
        client.pin_host()
        with vm.machine(vm.WORK / f"{mode}.log", f"r8q.lab r8q.{mode}_test systemd.show_status=0",
                        root=image, ssh=True, kernel=vm.BOARD_KERNEL) as proc:
            client.wait_boot(proc)
            vm.verify_board_release(client.shell("uname -r"))
            client.check_services()
            client.checkpoint()
            start = time.monotonic()
            output = client.shell("umask 077; export RAYON_NUM_THREADS=1 UV_THREADPOOL_SIZE=2; " +
                                  command, timeout=1200 if mode == "watchdog" else 2700)
            acceptance.require_markers(output, markers)
            print(*markers, sep="\n", flush=True)
            elapsed = time.monotonic() - start
            print(f"{mode} operation checks completed in {elapsed:.1f}s", flush=True)
            # Allow the 30-second canary loop to advance even on a faster host.
            time.sleep(max(0, 35 - elapsed))
            client.checkpoint()
            client.shell("systemctl is-active --quiet r8q-lab-end.path; touch finish-lab")
            if proc.wait(timeout=300) != 0:
                raise RuntimeError("Guest did not power down")
        vm.check_disk(image)
    print(f"R8Q_{mode.upper()}_ACCEPTED", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["native", "python", "watchdog"])
    args = parser.parse_args()
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as path:
            exercise(Path(path), args.mode)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
