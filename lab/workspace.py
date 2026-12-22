#!/usr/bin/env python3
"""Run an isolated writable task with one intended restart and a subsequent cold boot."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import acceptance
import vm


def exercise(directory):
    with vm.copy_disk(vm.BASE) as image:
        vm.check_disk(image)
        vm.audit_base(image)
        client = acceptance.Client(directory, image)
        acceptance.profile(image, client.key, "workspace", board=True)
        client.pin_host()
        for phase, marker in (("first", "RECOVERED"), ("cold", "PERSISTED")):
            flags = "r8q.lab r8q.workspace_test systemd.show_status=0"
            log = vm.WORK / f"workspace-{phase}.log"
            with vm.machine(log, flags, root=image, ssh=True, kernel=vm.BOARD_KERNEL) as proc:
                client.wait_boot(proc)
                vm.verify_board_release(client.shell("uname -r"))
                if phase == "first":
                    client.check_auth()
                client.check_services()
                output = client.shell("/etc/r8q/jobs/workspace " + phase, timeout=900)
                if output != "R8Q_WORKSPACE_" + marker:
                    raise RuntimeError("Missing workspace recovery evidence")
                print(output, flush=True)
                client.checkpoint()
                client.shell("systemctl is-active --quiet r8q-lab-end.path; touch finish-lab")
                if proc.wait(timeout=300):
                    raise RuntimeError("Guest shutdown failed")
            vm.check_disk(image)
    print("R8Q_WORKSPACE_ACCEPTED")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            exercise(Path(tmp))
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
