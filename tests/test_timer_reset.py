"""Only one watchdog reset with matching guest evidence may pass."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))

CONSOLE = """R8Q_TIMER_START
R8Q_TIMER_ARMED
R8Q_TIMER_START
R8Q_TIMER_CAUSE
R8Q_TIMER_RETAINED
"""
EVENTS = [{"event": "WATCHDOG", "data": {"action": "reset"}},
          {"event": "RESET", "data": {"guest": True, "reason": "guest-reset"}},
          {"event": "SHUTDOWN", "data": {"guest": True, "reason": "guest-shutdown"}}]


class TimerResetTest(unittest.TestCase):
    def test_require_one_complete_cycle(self):
        from timer_reset import verify
        verify(CONSOLE, EVENTS)
        for log in [CONSOLE + CONSOLE, CONSOLE + "Kernel panic", CONSOLE[::-1],
                    *[CONSOLE.replace(line, "", 1) for line in CONSOLE.splitlines()]]:
            with self.assertRaises(RuntimeError):
                verify(log, EVENTS)
        for events in (EVENTS[1:], EVENTS[:2], EVENTS * 2, EVENTS[::-1],
                       [EVENTS[0] | {"data": {"action": "pause"}}, *EVENTS[1:]],
                       [EVENTS[0], {"event": "RESET", "data": {"guest": False}}, EVENTS[2]],
                       [*EVENTS[:2], {"event": "SHUTDOWN", "data": {"guest": False}}]):
            with self.assertRaises(RuntimeError):
                verify(CONSOLE, events)

    def test_virtual_watchdog_requires_an_isolated_diskless_run(self):
        import vm
        options = {"kernel": Path(__file__), "initrd": Path(__file__),
                   "reset_qmp": "/tmp/r8q-abc123/monitor", "reboot": True}
        arg = "rdinit=/init r8q.timer_reset"
        cmd = vm.command(arg, **options)
        self.assertIn("i6300esb", cmd)
        self.assertIn("watchdog=reset", cmd)
        self.assertNotIn("-drive", cmd)
        for change in [{"root": Path("/work/test")}, {"ssh": True}, {"reboot": False},
                       {"profile": Path("/work/foo")}, {"initrd": None},
                       {"reset_qmp": "/tmp/r8q-abc123/monitor,external"}]:
            with self.assertRaises(ValueError):
                vm.command(arg, **(options | change))
        for line in ("", "flag=r8q.timer_reset", "r8q.timer_reset=no"):
            with self.assertRaises(ValueError):
                vm.command(line, **options)
