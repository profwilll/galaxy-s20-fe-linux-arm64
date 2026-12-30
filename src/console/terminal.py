"""An interactive PTY attached to one project in the existing tmux server."""
import ctypes as c
import errno
import os
import signal
import struct
import subprocess
import termios
import time

import hub

CELL = struct.Struct("=6I8B")
SPECIAL = {"Enter": 1, "Tab": 2, "⌫": 3, "Esc": 4,
           "↑": 5, "↓": 6, "←": 7, "→": 8, "PgUp": 13, "PgDn": 14}


def library(path):
    lib = c.CDLL(str(path), use_errno=True)
    signatures = {
        "panel_start": (c.c_int, c.c_int),
        "panel_show": (c.c_int, c.c_char_p, c.c_size_t),
        "panel_sleep": (c.c_int,),
        "term_size": (c.c_int, c.c_int, c.c_int),
        "term_feed": (c.c_size_t, c.c_char_p, c.c_size_t),
        "term_reply": (c.c_size_t, c.c_void_p, c.c_size_t),
        "term_key": (None, c.c_int, c.c_int, c.c_int),
        "term_snapshot": (c.c_int, c.c_void_p, c.c_size_t),
        "term_close": (None,),
    }
    for name, (rtype, *args) in signatures.items():
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, rtype
    return lib


class Terminal:
    def __init__(self, lib, path, action, rows, cols):
        self.lib, self.path, self.action = lib, path, action
        self.fd = self.pid = None
        self.pending = bytearray()
        self.reply = c.create_string_buffer(4096)
        self.resize(rows, cols)
        try:
            pid, fd = os.forkpty()
        except OSError:
            self.lib.term_close()
            raise
        if not pid:
            try:
                termios.tcsetwinsize(0, (rows, cols))
                os.environ["TERM"] = "xterm-256color"
                os.environ["COLORTERM"] = "truecolor"
                os.execv("/usr/local/bin/hub", ["hub", "open", path.name, action.key])
            except BaseException:
                os._exit(127)
        self.pid, self.fd = pid, fd
        os.set_blocking(fd, False)
        os.set_inheritable(fd, False)

    def resize(self, rows, cols):
        if self.lib.term_size(rows, cols):
            raise RuntimeError("Terminal size")
        self.rows, self.cols = rows, cols
        self.raw = c.create_string_buffer(rows * cols * CELL.size)
        if self.fd is not None:
            termios.tcsetwinsize(self.fd, (rows, cols))

    def drain(self):
        while (size := self.lib.term_reply(self.reply, len(self.reply))):
            self.pending.extend(self.reply.raw[:size])
            if len(self.pending) > 65536:
                raise OSError("Terminal input overflow")
        self.flush()

    def flush(self):
        if self.pending:
            try:
                count = os.write(self.fd, self.pending)
                del self.pending[:count]
            except BlockingIOError:
                pass

    def key(self, key, control=False):
        if key == "Espaço":
            key = " "
        if key in SPECIAL:
            self.lib.term_key(SPECIAL[key], 0, control)
        elif len(key) == 1:
            self.lib.term_key(0, ord(key), control)
        self.drain()

    def history(self, enter):
        target = "=" + hub.session(self.path, self.action) + ":"
        args = ["copy-mode", "-t", target] if enter else ["send-keys", "-t", target, "-X", "cancel"]
        try:
            result = subprocess.run(["tmux", "-N", *args], stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    def read(self):
        try:
            data = os.read(self.fd, 32768)
        except OSError as exc:
            if exc.errno == errno.EIO:
                return False
            if exc.errno in (errno.EINTR, errno.EAGAIN):
                return True
            raise
        if not data:
            return False
        if self.lib.term_feed(data, len(data)) != len(data):
            raise OSError("Terminal parser stopped")
        self.drain()
        return True

    def snapshot(self):
        if self.lib.term_snapshot(self.raw, len(self.raw)):
            raise OSError("Terminal snapshot")
        return self.raw.raw

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if self.pid is not None:
            # Kill only this local tmux client if hung, never the project server.
            for _ in range(25):
                if os.waitpid(self.pid, os.WNOHANG)[0]:
                    break
                time.sleep(.01)
            else:
                os.kill(self.pid, signal.SIGKILL)
                os.waitpid(self.pid, 0)
            self.pid = None
        self.lib.term_close()
