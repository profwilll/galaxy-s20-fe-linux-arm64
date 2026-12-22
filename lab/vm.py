#!/usr/bin/env python3
"""Offline QEMU virt runs. The physical r8q DTB must never be supplied to virt."""
import argparse
import contextlib
from pathlib import Path
import os
import subprocess
import sys
import tempfile

EARLY_MIB = 896
WORK = Path("/work")
KERNEL = WORK / "kernel/arch/arm64/boot/Image"
BASE = WORK / "debian-arm64.ext4"


def disk(path, name, *, readonly=False):
    if not path.is_file() or path.is_symlink() or path.parent.resolve() != WORK:
        raise ValueError(f"Expected a local regular disk file under /work: {path}")
    ro = ",readonly=on" if readonly else ""
    return ["-drive", f"file={path},if=none,id={name},format=raw{ro}",
            "-device", f"virtio-blk-device,drive={name}"]


def command(args, *, root=None, profile=None, ssh=False, reboot=False, initrd=None):
    if not KERNEL.is_file():
        raise ValueError("Build the raw ARM64 kernel with make kernel first")
    cmd = [
        "qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a76",
        "-accel", "tcg,thread=multi", "-smp", "2", "-m", "1536" if ssh else str(EARLY_MIB),
        "-nodefaults", "-display", "none", "-serial", "stdio", "-monitor", "none",
        "-device", "virtio-rng-device", "-kernel", str(KERNEL),
    ]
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


def check_disk(image):
    subprocess.run(["e2fsck", "-fn", image], check=True)


def early():
    text = once("early", "rdinit=/init", "R8Q_EARLY_OK", 180)
    for token in ("R8Q_BOARD=qemu", "R8Q_PSTORE_MOUNTED", '"arch":"aarch64"', '"verified_bytes":4194304'):
        if token not in text:
            raise RuntimeError("Missing early diagnostic field: " + token)


def bootstrap():
    with copy_disk(WORK / "base-foreign.ext4") as tmp:
        once("debian-second-stage", "init=/r8q/bootstrap r8q.bootstrap", "R8Q_BOOTSTRAP_OK",
             7200, root=tmp)
        check_disk(tmp)
        manifest = BASE.with_suffix(".packages")
        with manifest.open("wb") as output:
            subprocess.run(["debugfs", "-R", "cat /r8q/base.packages", tmp],
                           stdout=output, check=True)
        if "openssh-server" not in manifest.read_text():
            raise RuntimeError("Incomplete Debian package manifest")
        tmp.replace(BASE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["early", "bootstrap"])
    args = parser.parse_args()
    os.umask(0o077)
    try:
        {"early": early, "bootstrap": bootstrap}[args.stage]()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
