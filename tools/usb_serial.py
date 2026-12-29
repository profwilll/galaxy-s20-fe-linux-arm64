#!/usr/bin/env python3
"""SSH ProxyCommand for one physically identified r8q USB console. No network configuration."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import select
import stat
import sys
import time
import tty

from usb_watch import native_gadget


def device(port, base=Path("/sys")):
    if not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*(?:\.[1-9][0-9]*)*", port):
        raise ValueError
    usb = (base / "bus/usb/devices" / port).resolve(strict=True)
    if not native_gadget(usb):
        raise ValueError
    matches = []
    for item in (base / "class/tty").glob("ttyACM*"):
        if re.fullmatch(r"ttyACM[0-9]+", item.name) and item.resolve().is_relative_to(usb):
            major, minor = (item / "dev").read_text().strip().split(":")
            matches.append((Path("/dev") / item.name, os.makedev(int(major), int(minor))))
    if len(matches) != 1:
        raise ValueError
    return matches[0]


def handshake(fd, status, timeout=5):
    request = b"\nR8Q/1 " + (b"STATUS" if status else b"CONNECT") + b"\n"
    limit = time.monotonic() + timeout
    while request:
        if not select.select([], [fd], [], max(0, limit - time.monotonic()))[1]:
            raise TimeoutError
        n = os.write(fd, request)
        if n <= 0:
            raise OSError
        request = request[n:]
    line = bytearray()
    while len(line) < 64:
        if not select.select([fd], [], [], max(0, limit - time.monotonic()))[0]:
            raise TimeoutError
        c = os.read(fd, 1)
        if not c:
            raise OSError
        line += c
        if c == b"\n":
            if status and re.fullmatch(rb"R8Q/1 UP [01] [01] [01]\n", line):
                return dict(zip(("userdata_node", "wlan0", "battery_temp"),
                                (v == b"1" for v in line.split()[2:]), strict=True))
            if not status and line == b"R8Q/1 OK\n":
                return None
            break
    raise ValueError


def proxy(fd, source=0, sink=1):
    """Bound both queues and preserve an SSH banner arriving with the handshake."""
    for descriptor in (fd, source, sink):
        os.set_blocking(descriptor, False)
    upstream, downstream, record = bytearray(), bytearray(), bytearray()
    done = False
    while True:
        reads, writes = [], []
        if done and not downstream:
            return
        if not done and not downstream:
            reads.append(fd)
        if not done and not upstream:
            reads.append(source)
        if downstream:
            writes.append(sink)
        if upstream:
            writes.append(fd)
        ready, writable, _ = select.select(reads, writes, [], 185)
        if not ready and not writable:
            raise TimeoutError
        for dest in writable:
            queue = upstream if dest == fd else downstream
            try:
                count = os.write(dest, queue)
            except BlockingIOError:
                continue
            if count <= 0:
                raise OSError
            del queue[:count]
        for src in ready:
            try:
                wanted = (2 if len(record) < 2 else 2 + int.from_bytes(record[:2], "big"))
                chunk = os.read(src, wanted - len(record) if src == fd else 32768)
            except BlockingIOError:
                continue
            if not chunk:
                if src == fd:
                    raise OSError
                done = True
            elif src == fd:
                record.extend(chunk)
                if len(record) >= 2:
                    length = int.from_bytes(record[:2], "big")
                    if length > 32768:
                        raise ValueError
                    if len(record) == length + 2:
                        if not length:
                            return
                        downstream.extend(record[2:])
                        record.clear()
            else:
                upstream.extend(chunk)


def ready_device(port):
    # A first request following a CDC hangup sometimes times out on CVJ1.
    # Only repeat the read-only status check. Never replay an SSH connection.
    for attempt in range(2):
        path, number = device(port)
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_NOCTTY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISCHR(info.st_mode) or info.st_rdev != number or device(port) != (path, number):
                raise ValueError
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            tty.setraw(fd)
            return fd, handshake(fd, True, timeout=2 + 3 * attempt)
        except TimeoutError:
            os.close(fd)
            if attempt:
                raise
            time.sleep(1.1)
        except BaseException:
            os.close(fd)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="physical Linux USB path from the earlier stock probe")
    parser.add_argument("--status", action="store_true", help="read three device presence flags only")
    args = parser.parse_args()
    if not args.status and (os.isatty(0) or os.isatty(1)):
        parser.error("use --status or run as SSH ProxyCommand")
    try:
        fd, result = ready_device(args.port)
        try:
            if args.status:
                print(" ".join(f"{k}={int(v)}" for k, v in result.items()))
            else:
                handshake(fd, False)
                proxy(fd)
        finally:
            os.close(fd)
    except (OSError, ValueError, OverflowError):
        sys.exit("No usable r8q console. Check the port, USB mode, cable and link readiness.")


if __name__ == "__main__":
    main()
