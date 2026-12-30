"""Local touch events, keyboard modes and screen lock. No device writes."""
import math
import hub

WIDTH, HEIGHT = 1080, 2400
LOCK_SECONDS = 180


class Contacts:
    """Translate Linux type B slot updates into one pointer at SYN_REPORT."""
    def __init__(self, x0, x1, y0, y1):
        if x1 <= x0 or y1 <= y0:
            raise ValueError("Invalid touch axes")
        self.xrange, self.yrange = (x0, x1), (y0, y1)
        self.slot = 0
        self.slots = {}
        self.active = set()
        self.pointer = self.prev = None
        self.cancel = self.dropped = False

    @staticmethod
    def scale(value, limits, size):
        low, high = limits
        return min(size-1, max(0, round((value-low)*(size-1)/(high-low))))

    def event(self, kind, code, value):
        if kind == 0 and code == 3:  # SYN_DROPPED
            was_down = self.pointer is not None
            self.dropped = True
            self.active.clear()
            self.slots.clear()
            self.pointer = None
            self.slot = 0
            if was_down:
                return ("cancel", 0, 0)
            return
        if self.dropped:
            if (kind, code) == (0, 0):
                self.dropped = False
            return
        if kind == 3:  # EV_ABS
            if code == 47:
                self.slot = value
            elif code == 57:
                if value >= 0:
                    self.active.add(self.slot)
                else:
                    self.active.discard(self.slot)
            elif code in (53, 54):
                pair = self.slots.setdefault(self.slot, [None, None])
                pair[code-53] = self.scale(value, self.xrange if code == 53 else self.yrange,
                                          WIDTH if code == 53 else HEIGHT)
            return
        if (kind, code) != (0, 0):
            return
        if not self.active:
            self.cancel = False
            if self.pointer is not None:
                self.pointer = None
                return ("up", *self.prev)
            return
        if self.cancel:
            return
        if len(self.active) > 1 or (self.pointer is not None and self.pointer not in self.active):
            self.cancel = True
            self.pointer = None
            return ("cancel", 0, 0)
        slot = next(iter(self.active))
        if slot not in self.slots or None in self.slots[slot]:
            return
        pos = tuple(self.slots[slot])
        if self.pointer is None:
            self.pointer, self.prev = slot, pos
            return ("down", *pos)
        if self.prev != pos:
            self.prev = pos
            return ("move", *pos)


class Lock:
    def __init__(self):
        self.revision = None
        self.until = self.retry = self.failures = 0

    def version(self):
        try:
            p = hub.PIN.stat()
            if p.st_mode & 0o077 or p.st_size != 48 or hub.PIN.is_symlink():
                return None
            return p.st_ino, p.st_ctime_ns
        except OSError:
            return None

    def configured(self):
        return self.version() is not None

    def wait(self, now):
        return max(0, math.ceil(self.retry - now))

    def try_pin(self, pin, now):
        rev = self.version()
        if not rev or self.wait(now):
            return False
        if hub.check_pin(pin) and rev == self.version():
            self.revision = rev
            self.failures = 0
            self.until = now + LOCK_SECONDS
            return True
        self.failures += 1
        if self.failures >= 5:
            self.retry = now + min(300, 30 * 2**min(4, self.failures - 5))
        return False

    def open(self, now):
        if not self.revision or now >= self.until or self.version() != self.revision:
            self.close()
            return False
        return True

    def close(self):
        self.revision = None
        self.until = 0


class Keyboard:
    def __init__(self):
        self.symbols = self.shift = self.control = False

    def press(self, key):
        if key in ("123", "ABC"):
            self.symbols = key == "123"
            self.shift = False
        elif key == "Ctrl":
            self.control = not self.control
        elif key == "Shift":
            self.shift = not self.shift
        else:
            control = self.control
            if self.shift and len(key) == 1 and not self.symbols:
                key = key.upper()
            self.control = False
            if not self.symbols:
                self.shift = False
            return key, control

    def rows(self):
        first = "1234567890"
        if self.symbols:
            rows = ("~`áéíóúãõç", "<>{}[]^%\\", "&+=_:;?") if self.shift else (
                "!@#$%&*()=", "-_+'\":;?/", "[]{}|~,")
        else:
            rows = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
            if self.shift:
                rows = tuple(row.upper() for row in rows)
        def keys(row):
            return [(char, 1) for char in row]
        return [
            keys(("Esc", "Ctrl", "Tab", "←", "↑", "↓", "→")),
            keys(first), keys(rows[0]), keys(rows[1]),
            [("Shift", 1.5), *keys(rows[2]), ("⌫", 1.5)],
            [("ABC" if self.symbols else "123", 1.5), ("/", 1), ("-", 1),
             ("Espaço", 3.5), (".", 1), ("Enter", 2)],
        ]
