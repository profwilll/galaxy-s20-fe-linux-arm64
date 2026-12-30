#!/usr/bin/python3
"""Physical console entry point. Start with python3 -I -B as a system service."""
import fcntl
import os
from pathlib import Path
import pwd
import select
import signal
import struct
import sys
import time

INPUT = struct.Struct("@llHHi")
BRIGHTNESS = "/sys/class/backlight/panel0-backlight/brightness"


def input_fd(name):
    for entry in Path("/sys/class/input").glob("event[0-9]*"):
        if (entry / "device/name").read_text().strip() == name:
            fd = os.open("/dev/input/" + entry.name,
                         os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
            # EVIOCGNAME, independent of enumeration order.
            value = fcntl.ioctl(fd, 0x80804506, bytes(128)).split(b"\0", 1)[0]
            if value != name.encode():
                raise RuntimeError("Input device changed")
            return fd
    raise RuntimeError("Input device unavailable")


def axes(fd):
    out = []
    for code in (53, 54):  # EVIOCGABS(ABS_MT_POSITION_X/Y)
        data = fcntl.ioctl(fd, 0x80184540 + code, bytes(24))
        out.extend(struct.unpack("6i", data)[1:3])
    return out


def devices():
    if not sys.flags.isolated or os.geteuid() != 0 or os.uname().machine != "aarch64":
        raise RuntimeError("Use the handset service")
    if ("r8q.target=G780GXXS3CVJ1" not in Path("/proc/cmdline").read_text().split()
            or "-r8q-debian" not in os.uname().release or not Path("/etc/r8q-id").is_file()
            or Path("/r8q").exists()):
        raise RuntimeError("Unsupported boot target")
    user = pwd.getpwnam("agent")
    if user.pw_uid < 1000 or user.pw_gid < 1000 or user.pw_dir != "/home/agent":
        raise RuntimeError("Missing development account")
    drm = os.open("/dev/dri/card0", os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
    brightness = os.open(BRIGHTNESS, os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    touch, power = input_fd("sec_touchscreen"), input_fd("qpnp_pon")
    os.setgroups([])
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    if os.getresuid() != (user.pw_uid,)*3 or os.getresgid() != (user.pw_gid,)*3:
        raise RuntimeError("Privilege drop failed")
    os.umask(0o077)
    os.environ.clear()
    os.environ.update(HOME=user.pw_dir, USER=user.pw_name, LOGNAME=user.pw_name, LANG="C.UTF-8",
                      PATH="/usr/local/bin:/usr/bin:/bin", SHELL="/bin/bash")
    os.chdir(user.pw_dir)
    return drm, brightness, touch, power


def events(fd):
    data = os.read(fd, 128 * INPUT.size)
    if not data:
        raise OSError("Missing input device")
    for _, _, kind, code, value in INPUT.iter_unpack(data):
        yield kind, code, value


def run():
    drm, brightness, touch, power = devices()
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    from app import App
    from controls import Contacts
    from terminal import library

    lib = library(root / "console.so")
    init = lib.panel_start(drm)
    if init:
        raise RuntimeError(f"DSI initialization failed ({init})")
    contacts = Contacts(*axes(touch))
    app = App(lib, time.monotonic())
    lit = False
    draw_at = 0
    first_touch = True
    print("Console ready as agent. DSI 1080x2400 60 Hz and touch input available.", flush=True)
    try:
        while True:
            now = time.monotonic()
            app.tick(now)
            if app.dirty and (now >= draw_at or app.sleeping):
                image = app.paint(now)
                if image is None:
                    if lit and lib.panel_sleep():
                        raise RuntimeError("Cannot blank DSI")
                    lit = False
                else:
                    frame = image.tobytes("raw", "BGRX")
                    if lib.panel_show(frame, len(frame)):
                        raise RuntimeError("Cannot scan out DSI frame")
                    del frame, image
                    if not lit:
                        os.lseek(brightness, 0, os.SEEK_SET)
                        os.write(brightness, b"96\n")
                        lit = True
                draw_at = now + .05
            readers, writers = [touch, power], []
            if app.term:
                readers.append(app.term.fd)
                if app.term.pending:
                    writers.append(app.term.fd)
            wait = None if app.sleeping else (.05 if app.pointer else .5)
            if app.dirty and not app.sleeping:
                wait = max(0, draw_at-time.monotonic())
            ready, writable, _ = select.select(readers, writers, [], wait)
            now = time.monotonic()
            if power in ready:
                for kind, code, value in events(power):
                    if (kind, code, value) == (1, 116, 1):
                        if app.sleeping:
                            app.wake(now)
                        else:
                            app.lock()
            if touch in ready:
                for parts in events(touch):
                    event = contacts.event(*parts)
                    if event:
                        if first_touch and event[0] == "down":
                            print("Touch input received.", flush=True)
                            first_touch = False
                        app.touch(*event, now)
            if app.term and app.term.fd in writable:
                app.term.flush()
            if app.term and app.term.fd in ready:
                if not app.term.read():
                    app.detach()
                    app.note = "Sessão encerrada."
                app.dirty = True
    finally:
        lib.panel_sleep()
        app.detach()


def stop(*_):
    raise SystemExit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    run()
