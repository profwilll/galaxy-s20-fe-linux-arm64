"""Native smoke test. Uses synthetic data, no real input, display, tmux or credentials."""
import ctypes
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

base = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(base))
from app import App
from controls import Keyboard
import hub
from screen import Canvas, grid
from terminal import CELL, library, SPECIAL


class LocalScreen(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        for key, value in (("ROOT", folder / "work"), ("PIN", folder / "pin"),
                           ("ACCOUNTS", folder / "accounts"), ("sessions", lambda: {"hub"})):
            cm = patch.object(hub, key, value)
            cm.start()
            self.addCleanup(cm.stop)
        for i in range(12):
            git = hub.ROOT / f"sample-{i:02}" / ".git"
            git.mkdir(parents=True)
            (git / "HEAD").write_text("ref: refs/heads/main\n")
        self.now = 1000
        self.app = App(None, self.now)

    def press(self, name):
        c = self.app.canvas
        l, t, r, b = next(btn.box for btn in c.buttons if btn.name == name)
        for kind in ("down", "up"):
            self.now += .1
            self.app.touch(kind, (l+r)//2, (t+b)//2, self.now)
            self.app.paint(self.now)

    def test_enrollment_wake_touch_paging_and_lock(self):
        self.assertEqual(self.app.paint(self.now).size, (1080, 2400))
        self.assertEqual([b.name for b in self.app.canvas.buttons], ["sleep"])
        self.press("sleep")
        self.assertIsNone(self.app.canvas)
        hub.save_pin("124789")
        for kind in ("down", "up"):
            self.app.touch(kind, 200, 1200, self.now)
            self.app.paint(self.now)
        self.assertEqual(self.app.pin, "")
        for char in "124789":
            self.press(char)
        self.press("next")
        self.press("project/9")
        self.assertEqual(self.app.selected.name, "sample-09")
        self.assertTrue(any(btn.name == "open/shell" for btn in self.app.canvas.buttons))
        self.press("back")
        self.assertEqual(self.app.page, 1)
        self.app.tick(self.now + 181)
        self.assertTrue(self.app.sleeping)
        self.assertIsNone(self.app.canvas)
        self.assertFalse(self.app.repos)

    def test_terminal_replies_snapshot_and_keyboard_targets(self):
        lib = library(base / "console.so")
        self.addCleanup(lib.term_close)
        self.assertNotEqual(lib.term_size(-1, 8), 0)
        path = hub.projects()[0]
        action = hub.actions(path)[1]
        reply = ctypes.create_string_buffer(128)
        for compact in (False, True):
            for visible in (True, False):
                rows, cols, *_ = grid(visible, compact)
                self.assertEqual(lib.term_size(rows, cols), 0)
                data = "\033[H\033[32mOlá\033[0m\033[6n".encode()
                self.assertEqual(lib.term_feed(data, len(data)), len(data))
                n = lib.term_reply(reply, len(reply))
                self.assertEqual(reply.raw[:n], b"\033[1;4R")
                buf = ctypes.create_string_buffer(CELL.size * rows * cols)
                self.assertNotEqual(lib.term_snapshot(buf, len(buf)-1), 0)
                self.assertEqual(lib.term_snapshot(buf, len(buf)), 0)
                self.assertEqual("".join(chr(x[0]) for x in
                                         CELL.iter_unpack(buf.raw[:3*CELL.size])), "Olá")
                term = type("Screen", (), {"action": action, "path": path,
                                           "snapshot": lambda _: buf.raw})()
                canvas = Canvas(now="12:00", charge=70)
                keyboard = Keyboard()
                canvas.terminal(term, keyboard, visible, compact, False)
                self.assertEqual(len(canvas.image.tobytes("raw", "BGRX")), 1080*2400*4)
                self.assertEqual(visible, any(b.name == "key/Enter" for b in canvas.buttons))
                for button in canvas.buttons:
                    l, t, r, b = button.box
                    self.assertTrue(0 <= l < r <= 1080 and 0 <= t < b <= 2400)
                    self.assertEqual(canvas.hit((l+r)//2, (t+b)//2), button.name)
        for key, code, ctrl, expected in [(0, ord("c"), 1, b"\x03"),
                                          (SPECIAL["Enter"], 0, 0, b"\r"),
                                          (SPECIAL["↑"], 0, 0, b"\033[A")]:
            lib.term_key(key, code, ctrl)
            n = lib.term_reply(reply, len(reply))
            self.assertEqual(reply.raw[:n], expected)

    def test_back_and_lock_leave_history_before_detaching(self):
        for method in (self.app.detach, self.app.lock):
            term = Mock()
            self.app.term = term
            self.app.history = True
            method()
            self.assertEqual(term.mock_calls, [call.history(False), call.close()])
            self.assertIsNone(self.app.term)

    def test_account_display_tracks_explicit_choices_without_guessing(self):
        path = hub.projects()[0]
        self.assertIsNone(hub.account(path, default=None))
        hub.account(path, "2")
        hub.save_pin("290457")
        self.assertTrue(self.app.gate.try_pin("290457", self.now))
        self.app.selected = path
        with patch.object(Canvas, "actions") as actions:
            self.app.paint(self.now)
            self.assertEqual(actions.call_args.kwargs["account"], "2")
            hub.ACCOUNTS.write_text("{")
            self.app.paint(self.now)
            self.assertIsNone(actions.call_args.kwargs["account"])
            self.assertIn("Supabase", actions.call_args.kwargs["note"])


if __name__ == "__main__":
    unittest.main()
