#!/usr/bin/env python3
"""Generate the static board list, then exercise only QEMU virt's own peripherals."""
from pathlib import Path
import sys

import vm
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from driver_audit import REQUIRED

VIRT = {"/pl031@9010000": "arm,pl031", "/pl011@9000000": "arm,pl011",
        "/gpio-keys": "gpio-keys", "/pcie@10000000": "pci-host-ecam-generic"}


def table(identity, nodes):
    return identity + "\n" + "".join(f"{path} {name}\n" for path, name in nodes.items())


def prepare():
    nodes = {path: name for path, (name, driver) in REQUIRED.items() if driver}
    (vm.WORK / "board-kernel/r8q.nodes").write_text(table("samsung,r8q qcom,sm8250", nodes))
    (vm.WORK / "virt.nodes").write_text(table("linux,dummy-virt", VIRT))


def test():
    text = vm.once("bindings", "rdinit=/init r8q.bindings_test", "R8Q_BINDINGS_DONE", 180,
                   initrd=vm.WORK / "bindings.cpio.gz", kernel=vm.BOARD_KERNEL)
    reports = [row for row in text.splitlines() if row.startswith("R8Q_NODE ")]
    # The PrimeCell UART, serial controller and port share the parent's OF node.
    expected = [f"R8Q_NODE {node} " + ("multiple 3 3" if name == "arm,pl011" else "bound")
                for node, name in VIRT.items()]
    if reports != expected or text.splitlines().count("R8Q_BINDINGS_DONE") != 1:
        raise RuntimeError("Unexpected driver links. Review bindings.log")
    print("R8Q_BINDINGS_ACCEPTED", flush=True)


if __name__ == "__main__":
    {"prepare": prepare, "test": test}[sys.argv[1]]()
