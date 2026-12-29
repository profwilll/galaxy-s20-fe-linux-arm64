"""Exercise both halves through a raw PTY and an unprivileged loopback socket."""
import os
from pathlib import Path
import pty
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import usb_serial as serial


class SerialLinkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_device_pins_mode_port_and_exactly_one_interface(self):
        board = self.root / "bus/usb/devices/1-7"
        board.mkdir(parents=True)
        tty = self.root / "class/tty"
        tty.mkdir(parents=True)
        for name, value in (("idVendor", "1d6b"), ("idProduct", "0104"),
                            ("manufacturer", "r8q"), ("product", "r8q bringup")):
            (board / name).write_text(value + "\n")
        node = board / "ttyACM3"
        node.mkdir()
        (node / "dev").write_text("166:3\n")
        (tty / node.name).symlink_to(node)
        self.assertEqual(serial.device("1-7", self.root), (Path("/dev/ttyACM3"), os.makedev(166, 3)))
        for path in ("../1-7", "1-7/.", "1-8"):
            with self.assertRaises((ValueError, OSError)):
                serial.device(path, self.root)
        (tty / "ttyACM7").symlink_to(node)
        with self.assertRaises(ValueError):
            serial.device("1-7", self.root)
        (tty / "ttyACM7").unlink()
        (board / "manufacturer").write_text("SAMSUNG\n")
        (board / "product").write_text("SAMSUNG_Android\n")
        (board / "bDeviceClass").write_text("02\n")
        (board / "bNumInterfaces").write_text(" 2\n")
        self.assertEqual(serial.device("1-7", self.root), (Path("/dev/ttyACM3"), os.makedev(166, 3)))
        (board / "bNumInterfaces").write_text("3")
        with self.assertRaises(ValueError):
            serial.device("1-7", self.root)
        (board / "bNumInterfaces").write_text("2")
        (board / "idProduct").write_text("685d")
        with self.assertRaises(ValueError):
            serial.device("1-7", self.root)

    def test_reopen_only_after_status_timeout(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        tty_node = Path(os.ttyname(slave)), os.fstat(slave).st_rdev
        reply = {"userdata_node": True, "wlan0": False, "battery_temp": True}
        with mock.patch.object(serial, "device", return_value=tty_node), \
                mock.patch.object(serial.time, "sleep"), \
                mock.patch.object(serial, "handshake", side_effect=[TimeoutError, reply]) as fn:
            fd, result = serial.ready_device("1-7")
            os.close(fd)
            self.assertEqual(result, reply)
            self.assertEqual([call.args[1] for call in fn.call_args_list], [True, True])
            fn.reset_mock(side_effect=True)
            fn.side_effect = ValueError
            with self.assertRaises(ValueError):
                serial.ready_device("1-7")
            self.assertEqual(fn.call_count, 1)

    def start(self):
        binary = self.root / "link"
        subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        ROOT / "src/usb-link.c", "-o", binary], check=True, timeout=20)
        server = socket.socket()
        self.addCleanup(server.close)
        server.bind(("127.0.0.1", 0))
        server.settimeout(5)
        server.listen()
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        process = subprocess.Popen([binary, os.ttyname(slave), str(server.getsockname()[1])])
        self.addCleanup(process.wait, 3)
        self.addCleanup(process.kill)
        until = time.monotonic() + 3
        while termios.tcgetattr(slave)[3] & termios.ICANON:
            if time.monotonic() > until:
                self.fail("serial mode unchanged")
            time.sleep(0.01)
        os.set_blocking(master, False)
        return master, server, process

    def test_probe_binary_duplex_and_clean_eof(self):
        master, server, process = self.start()
        os.write(master, b"AT\r\n" + b"x" * 96 + b"\n")
        flags = serial.handshake(master, True)
        self.assertEqual(set(flags), {"userdata_node", "wlan0", "battery_temp"})
        self.assertTrue(all(type(x) is bool for x in flags.values()))
        self.assertIsNone(serial.handshake(master, False))
        remote, _ = server.accept()
        self.addCleanup(remote.close)
        remote.settimeout(5)
        client, local = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(local.close)
        client.settimeout(5)
        errors = []

        def relay():
            try:
                serial.proxy(master, local.fileno(), local.fileno())
            except Exception as exc:
                errors.append(exc)
            finally:
                local.close()

        thread = threading.Thread(target=relay, daemon=True)
        thread.start()
        for sender, receiver in ((remote, client), (client, remote), (remote, client)):
            data = os.urandom(131073)
            sender.sendall(data)
            received = bytearray()
            while len(received) < len(data):
                part = receiver.recv(len(data) - len(received))
                self.assertTrue(part)
                received.extend(part)
            self.assertTrue(received == data)
        remote.shutdown(socket.SHUT_WR)
        self.assertEqual(client.recv(1), b"")
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(process.wait(3), 0)

    def test_no_listener_never_grants_shell(self):
        master, server, process = self.start()
        server.close()
        with self.assertRaises(ValueError):
            serial.handshake(master, False)
        self.assertNotEqual(process.wait(3), 0)
