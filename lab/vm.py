#!/usr/bin/env python3
"""Offline QEMU virt runs. The physical r8q DTB must never be supplied to virt."""
import argparse
import contextlib
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote

EARLY_MIB = 896
WORK = Path("/work")
KERNEL = WORK / "kernel/arch/arm64/boot/Image"
BOARD_KERNEL = WORK / "board-kernel/arch/arm64/boot/Image"
BASE = WORK / "debian-arm64.ext4"


def disk(path, name, *, readonly=False):
    if not path.is_file() or path.is_symlink() or path.parent.resolve() != WORK:
        raise ValueError(f"Expected a local regular disk file under /work: {path}")
    # QEMU virt can enumerate MMIO disks in reverse command-line order.
    # Give the Debian root and read-only seed distinct PCI slots.
    slot = {"rootdisk": "0x3", "seed": "0x4"}[name]
    ro = ",readonly=on" if readonly else ""
    return ["-drive", f"file={path},if=none,id={name},format=raw{ro}",
            "-device", f"virtio-blk-pci,drive={name},addr={slot}"]


def command(args, *, root=None, profile=None, ssh=False, reboot=False, initrd=None, kernel=None,
            reset_qmp=None):
    kernel = kernel or KERNEL
    if not kernel.is_file():
        raise ValueError("Build the raw ARM64 kernel with make kernel first")
    cmd = [
        "qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a76",
        "-accel", "tcg,thread=multi,tb-size=128", "-smp", "2", "-m", "1536" if ssh else str(EARLY_MIB),
        "-nodefaults", "-display", "none", "-serial", "stdio", "-monitor", "none",
        "-device", "virtio-rng-device", "-kernel", str(kernel),
    ]
    if reset_qmp is not None:
        if (root or profile or ssh or not reboot or not initrd or "r8q.timer_reset" not in args.split()
                or not re.fullmatch(r"/tmp/r8q-[a-z0-9_]+/monitor", reset_qmp)):
            raise ValueError("The reset fixture requires a diskless, offline watchdog test")
        cmd += ["-device", "i6300esb", "-action", "watchdog=reset",
                "-qmp", "unix:" + reset_qmp + ",server=on,wait=on"]
    if "r8q.clock_test" in args.split():
        # Reproduce a stale RTC on both launches of the isolated SNTP test.
        epoch, = [arg.split("=", 1)[1] for arg in args.split() if arg.startswith("r8q.clock_epoch=")]
        rtc = datetime.fromtimestamp(int(epoch) - 14400, tz=timezone.utc)
        cmd += ["-rtc", f"base={rtc:%Y-%m-%dT%H:%M:%S},clock=vm"]
    if not reboot:
        cmd.append("-no-reboot")
    if root:
        cmd += disk(root, "rootdisk")
        args += " root=/dev/vda rootfstype=ext4 rootwait rw"
    else:
        cmd += ["-initrd", str(initrd or WORK / "early.cpio.gz")]
    if profile:
        cmd += disk(profile, "seed", readonly=True)
    if ssh:
        # No routable container interface. Forward only the test namespace's loopback.
        cmd += ["-netdev", "user,id=net0,restrict=on,hostfwd=tcp:127.0.0.1:2222-:22",
                "-device", "virtio-net-device,netdev=net0"]
    else:
        cmd += ["-nic", "none"]
    return cmd + ["-append", "console=ttyAMA0 loglevel=5 panic=-1 " + args]


@contextlib.contextmanager
def machine(log, args, **kwargs):
    argv = command(args, **kwargs)
    with log.open("wb") as console:
        print(f"QEMU console in {log}", flush=True)
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=console,
                                stderr=subprocess.STDOUT)
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def once(name, args, marker, seconds, **kwargs):
    log = WORK / f"{name}.log"
    with machine(log, args, **kwargs) as vm:
        rc = vm.wait(timeout=seconds)
    text = log.read_text(errors="replace")
    if rc or marker not in text or "Kernel panic" in text:
        raise RuntimeError(f"{name} failed. Inspect {log}")
    print(marker, flush=True)
    return text


@contextlib.contextmanager
def copy_disk(source):
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"Missing regular base image {source}")
    fd, name = tempfile.mkstemp(dir=WORK, suffix=".ext4")
    os.close(fd)
    tmp = Path(name)
    try:
        subprocess.run(["cp", "--sparse=always", "--reflink=auto", source, tmp], check=True)
        yield tmp
    finally:
        tmp.unlink(missing_ok=True)


def check_disk(image, *, interrupted=False):
    # A non-writing check skips journal replay. Insist on a clean shutdown too.
    header = subprocess.check_output(["dumpe2fs", "-h", image], text=True,
                                     env={**os.environ, "LC_ALL": "C"})
    fields = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in header.splitlines())}
    flags = fields.get("Filesystem features", "").split()
    if interrupted:
        if not {"has_journal", "needs_recovery"} <= set(flags):
            raise RuntimeError("Interrupted VM did not leave a journal requiring recovery")
        # Boot the disposable disk to replay it. Do not repair it on the workstation.
        return
    if (fields.get("Filesystem state") != "clean" or "needs_recovery" in flags
            or "has_journal" not in flags):
        raise RuntimeError("Guest disk is not a cleanly closed journaled filesystem")
    subprocess.run(["e2fsck", "-fn", image], check=True)


def verify_board_release(value):
    tool = Path(__file__).resolve().parents[1] / "tools/kernel-release"
    release = subprocess.check_output([tool], text=True, timeout=10).strip().removeprefix("linux-")
    if value != release + "-r8q-board-lab":
        raise ValueError("Guest is not running the pinned board lab build")


def early(*, board=False):
    text = once("board-early" if board else "early", "rdinit=/init", "R8Q_EARLY_OK", 180,
                kernel=BOARD_KERNEL if board else KERNEL)
    for token in ("R8Q_BOARD=qemu", "R8Q_PSTORE_MOUNTED", '"arch":"aarch64"', '"verified_bytes":4194304'):
        if token not in text:
            raise RuntimeError("Missing early diagnostic field: " + token)


def check_packages(installed, lock):
    expected = []
    for row in lock.splitlines():
        _, filename = row.split()
        name, version, arch = filename.split("_")
        if arch not in ("arm64.deb", "all.deb"):
            raise ValueError("Unexpected architecture in package lock")
        expected.append((name, unquote(version)))
    found = []
    for row in installed.splitlines():
        name, version = row.split("\t")
        found.append((name.removesuffix(":arm64"), version))
    if not expected or sorted(found) != sorted(expected):
        raise ValueError("Installed Debian package set or versions differ from the lock")


def check_identity(machine_id_size, ssh_files, shadow):
    root = [row.split(":") for row in shadow.splitlines() if row.startswith("root:")]
    if (machine_id_size != "0" or "sshd_config" not in ssh_files or "ssh_host_" in ssh_files or
            len(root) != 1 or len(root[0]) < 2 or not root[0][1].startswith(("!", "*"))):
        raise ValueError("Missing or unsafe identity state in the base")


def audit_base(image):
    def inspect(command):
        return subprocess.check_output(["debugfs", "-R", command, image], text=True,
                                       env={**os.environ, "LC_ALL": "C"})

    stat = inspect("stat /etc/machine-id")
    size = re.search(r"\bSize:\s+(\d+)", stat)
    if not size or "Type: regular" not in stat:
        raise ValueError("Missing machine-id file")
    check_identity(size[1], inspect("ls -p /etc/ssh"), inspect("cat /etc/shadow"))
    packages = inspect("cat /r8q/base.packages")
    check_packages(packages, Path(__file__).with_name("debian.sha256").read_text())
    print(f"Verified {len(packages.splitlines())} installed packages, locked root and no machine or SSH identity")
    return packages


def bootstrap():
    with copy_disk(WORK / "base-foreign.ext4") as tmp:
        once("debian-second-stage", "init=/r8q/bootstrap r8q.bootstrap", "R8Q_BOOTSTRAP_OK",
             7200, root=tmp)
        check_disk(tmp)
        packages = audit_base(tmp)
        BASE.with_suffix(".packages").write_text(packages)
        tmp.replace(BASE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["early", "board-early", "bootstrap"])
    args = parser.parse_args()
    os.umask(0o077)
    try:
        {"early": early, "board-early": lambda: early(board=True), "bootstrap": bootstrap}[args.stage]()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
