#!/usr/bin/env python3
"""Confirm a watchdog reset from the emulator, the second kernel and retained RAM."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import pstore
import vm


def verify(log, events):
    observed = [line.strip() for line in log.splitlines() if line.startswith("R8Q_")]
    if ("Kernel panic" in log or observed != [
            "R8Q_TIMER_START", "R8Q_TIMER_ARMED", "R8Q_TIMER_START",
            "R8Q_TIMER_CAUSE", "R8Q_TIMER_RETAINED"]):
        raise RuntimeError("Incomplete timer or retained log evidence. Inspect timer-reset.log")
    if ([row.get("event") for row in events] != ["WATCHDOG", "RESET", "SHUTDOWN"]
            or events[0].get("data", {}).get("action") != "reset"
            or events[1].get("data", {}).get("guest") is not True
            or events[1].get("data", {}).get("reason") != "guest-reset"
            or events[2].get("data", {}).get("guest") is not True
            or events[2].get("data", {}).get("reason") != "guest-shutdown"):
        raise RuntimeError("Expected a watchdog reset followed by guest poweroff")


def monitor(path, proc):
    deadline = time.monotonic() + 180
    events = []
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        while True:
            if proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("QEMU failed before the monitor handshake")
            try:
                sock.connect(path)
                break
            except (FileNotFoundError, ConnectionRefusedError):
                time.sleep(0.1)
        sock.settimeout(20)
        with sock.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline(16384)):
                raise RuntimeError("Missing QMP greeting")
            sock.sendall(b'{"execute":"qmp_capabilities"}\r\n')
            if "return" not in json.loads(stream.readline(16384)):
                raise RuntimeError("Failed QMP negotiation")
            while time.monotonic() < deadline:
                sock.settimeout(max(1.0, deadline - time.monotonic()))
                line = stream.readline(16384)
                if not line:
                    break
                row = json.loads(line)
                event = row.get("event")
                if event in {"WATCHDOG", "RESET", "SHUTDOWN"}:
                    events.append(row)
                    print("QMP", event, row.get("data", {}), flush=True)
                    if sum(item["event"] == event for item in events) > 1:
                        raise RuntimeError("Stopping a repeated reset or shutdown")
                    if event == "SHUTDOWN":
                        break
    return events


def run():
    os.umask(0o077)
    log = vm.WORK / "timer-reset.log"
    kernel = vm.WORK / "timer-kernel/arch/arm64/boot/Image"
    initrd = vm.WORK / "timer.cpio.gz"
    flags = pstore.parameters(timer_reset=True)
    control = vm.once("timer-absent", flags, "R8Q_TIMER_DEVICE_MISMATCH", 90,
                      initrd=initrd, kernel=kernel)
    if "R8Q_TIMER_ARMED" in control or control.count("R8Q_TIMER_START") != 1:
        raise RuntimeError("Unexpected timer activation in the negative control")
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="r8q-") as tmp:
        path = str(Path(tmp) / "monitor")
        with vm.machine(log, flags, reboot=True, reset_qmp=path,
                        initrd=initrd, kernel=kernel) as proc:
            events = monitor(path, proc)
            if proc.wait(timeout=30):
                raise RuntimeError("Unexpected QEMU exit")
    verify(log.read_text(errors="replace"), events)
    print("R8Q_TIMER_RESET_OK")


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
