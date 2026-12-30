"""Local interaction state shared by the on-device loop and offline tests."""
import unicodedata

import hub
from controls import Keyboard, Lock, LOCK_SECONDS
from screen import Canvas, PAGE, grid
from terminal import Terminal


def branch(path):
    head = path / ".git/HEAD"
    try:
        if not head.is_file() or head.is_symlink():
            return "Git"
        with head.open("rb") as f:
            text = f.read(256).decode("utf-8", "replace").strip()
        if not text.startswith("ref: refs/heads/"):
            return "HEAD destacado"
        return "".join(ch for ch in text[16:] if ch.isprintable()
                       and unicodedata.category(ch) != "Cf") or "Git"
    except OSError:
        return "Git"


class App:
    def __init__(self, lib, now):
        self.lib = lib
        self.gate = Lock()
        self.term = self.canvas = None
        self.sleeping = True
        self.page = 0
        self.pointer = None
        self.repeated = False
        self.note = self.pin = ""
        self.selected = None
        self.enrolled = False
        self.repos = []
        self.compact = False
        self.dirty = True
        self.wake(now)

    def wake(self, now):
        self.sleeping = False
        self.last = self.refresh = now
        self.dirty = True
        self.enrolled = self.gate.configured()
        self.pin = self.note = ""
        self.pointer = None

    def detach(self):
        if self.term:
            if self.history:
                self.term.history(False)
                self.history = False
            self.term.close()
            self.term = None
        self.dirty = True
        self.pointer = self.canvas = None
        self.refresh = 0

    def lock(self):
        self.gate.close()
        self.sleeping = self.dirty = True
        self.detach()
        self.selected = None
        self.repos = []
        self.page = 0
        self.pin = self.note = ""

    def menu(self):
        self.repos = hub.projects()
        self.active = hub.sessions()
        self.page = min(self.page, max(0, (len(self.repos)-1)//PAGE))
        if self.selected not in self.repos:
            self.selected = None
        self.available = {p: hub.actions(p) for p in self.repos}

    def running(self, path):
        return {a.key for a in self.available[path] if hub.session(path, a) in self.active}

    def tick(self, now):
        if self.sleeping:
            return
        if self.gate.revision is not None and not self.gate.open(now):
            self.lock()
            return
        if not self.gate.revision and now-self.last >= 35:
            self.lock()
            return
        if now >= self.refresh and self.pointer is None:
            if not self.gate.revision:
                self.enrolled = self.gate.configured()
            self.dirty = True
            self.refresh = now + (1 if self.gate.wait(now) or not self.enrolled else 12)
        if self.term and self.pointer in ("key/⌫", "key/←", "key/→", "key/↑", "key/↓"):
            if now >= self.repeat_at:
                self.activate(self.pointer, now)
                self.repeat_at = now + .085
                self.repeated = True

    def paint(self, now):
        self.dirty = False
        if self.sleeping:
            return None
        if self.gate.revision and not self.gate.open(now):
            self.lock()
            return None
        c = Canvas(self.pointer)
        if not self.gate.revision:
            c.locked(len(self.pin), self.enrolled, self.note, self.gate.wait(now))
        elif self.term:
            c.terminal(self.term, self.keyboard, self.shown, self.compact, self.history)
        else:
            if self.pointer is None:
                self.menu()
            if self.selected:
                note = self.note
                try:
                    account = hub.account(self.selected, default=None)
                except (OSError, ValueError):
                    account = None
                    note = "Revise as contas do Supabase no Termius."
                c.actions(self.selected.name, branch(self.selected), self.available[self.selected],
                          self.running(self.selected), note=note, account=account)
            else:
                c.projects([(p.name, branch(p), len(self.running(p))) for p in self.repos], self.page)
        self.canvas = c
        return c.image

    def touch(self, kind, x, y, now):
        if kind == "cancel":
            self.pointer = None
            self.dirty = True
            return
        if self.sleeping:
            if kind == "down":
                self.wake(now)
            return
        if self.gate.revision:
            if not self.gate.open(now):
                self.lock()
                return
            self.gate.until = now + LOCK_SECONDS
        self.last = now
        if not self.canvas:
            return
        key = self.canvas.hit(x, y)
        if kind == "down":
            self.pointer = key
            self.repeat_at = now + .48
            self.repeated = False
            self.dirty = True
        elif self.pointer is not None and (kind == "up" or key != self.pointer):
            selected = self.pointer
            self.pointer = None
            self.dirty = True
            if kind == "up" and key == selected and not self.repeated:
                self.activate(selected, now)

    def activate(self, name, now):
        self.dirty = True
        if name in ("lock", "sleep"):
            self.lock()
            return
        if not self.gate.open(now):
            if not self.enrolled or self.gate.wait(now):
                return
            self.note = ""
            if name == "del":
                self.pin = self.pin[:-1]
            elif len(name) == 1 and name in "0123456789":
                self.pin += name
                if len(self.pin) == hub.PIN_LENGTH:
                    if not self.gate.try_pin(self.pin, now):
                        self.note = "PIN incorreto"
                    self.pin = ""
                    self.canvas = None
                    self.refresh = now
            return
        self.note = ""
        if name == "back":
            if self.term:
                self.detach()
            else:
                self.selected = None
            self.canvas = None
        elif self.term:
            self.terminal_action(name)
        elif name in ("prev", "next"):
            self.page = max(0, self.page + (1 if name == "next" else -1))
            self.canvas = None
        elif name.startswith("project/"):
            self.selected = self.repos[int(name.split("/")[1])]
            self.canvas = None
        elif name.startswith("open/") and self.selected:
            try:
                path, action = hub.find(self.selected.name, name.split("/")[1])
                if "hub" not in hub.sessions():
                    raise ValueError("tmux unavailable")
                self.keyboard = Keyboard()
                self.shown, self.history = True, False
                self.term = Terminal(self.lib, path, action, *grid(True, self.compact)[:2])
                self.canvas = None
            except (OSError, ValueError):
                self.note = "Não foi possível abrir a sessão."

    def terminal_action(self, name):
        if name in ("keyboard", "size"):
            if name == "keyboard":
                self.shown = not self.shown
            else:
                self.compact = not self.compact
            self.term.resize(*grid(self.shown, self.compact)[:2])
            self.canvas = None
        elif name == "history":
            if self.term.history(not self.history):
                self.history = not self.history
        elif name in ("up", "down") and self.history:
            self.term.key("PgUp" if name == "up" else "PgDn")
        elif name.startswith("key/"):
            combo = self.keyboard.press(name[4:])
            if combo:
                self.term.key(*combo)
                if self.history and combo[0] in ("q", "Esc", "Enter"):
                    self.history = False
