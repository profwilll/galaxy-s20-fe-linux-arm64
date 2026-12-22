"""Transport tests stay inside an isolated virtual machine."""
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1] / "lab"
sys.path.insert(0, str(LAB))
acceptance = importlib.import_module("acceptance")
vm = importlib.import_module("vm")
sys.path.pop(0)


class TransportTest(unittest.TestCase):
    def test_bound_tcg_memory_even_in_client_profile(self):
        args = vm.command("r8q.lab", ssh=True, kernel=Path(__file__))
        self.assertIn("tb-size=128", args[args.index("-accel") + 1].split(","))

    def test_board_is_an_explicit_kernel_choice_on_a_virtual_machine(self):
        markers = 'R8Q_BOARD=qemu R8Q_PSTORE_MOUNTED "arch":"aarch64" "verified_bytes":4194304'
        with patch.object(vm, "once", return_value=markers) as run:
            vm.early(board=True)
            self.assertEqual(run.call_args.kwargs["kernel"], vm.BOARD_KERNEL)
            self.assertEqual(run.call_args.args[0], "board-early")
            vm.early()
            self.assertEqual(run.call_args.kwargs["kernel"], vm.KERNEL)
        args = vm.command("rdinit=/init", kernel=Path(__file__))
        self.assertNotIn("-dtb", args)
        self.assertNotIn("-drive", args)
        self.assertIn("virt,gic-version=3", args)

    def test_genuine_board_variant_required_for_each_ssh_boot(self):
        vm.verify_board_release("6.18.70-r8q-board-lab")
        for release in ("6.18.70-r8q-lab", "6.18.69-r8q-board-lab", "6.18.70-r8q-board-lab+"):
            with self.assertRaises(ValueError):
                vm.verify_board_release(release)

    def test_version_after_a_setup_banner(self):
        self.assertEqual(acceptance.version_number(
            "Package extraction took 19617ms\nGitHub Copilot CLI 1.0.92.\n"), "1.0.92")
        self.assertEqual(acceptance.version_number("v22.23.3"), "22.23.3")
        for text in ("Package extraction took 2.1s", "10.0.0.1", ""):
            with self.assertRaises(ValueError):
                acceptance.version_number(text)

    def test_no_network_interface_by_default(self):
        args = vm.command("r8q.usb_test", kernel=Path(__file__))
        self.assertIn("-nic", args)
        self.assertEqual(args[args.index("-nic") + 1], "none")
        self.assertNotIn("-netdev", args)

    def test_usb_requires_networkd_after_attach_and_reconnect(self):
        markers = ["R8Q_USB_AUTO_ADDRESS", "R8Q_USB_AUTO_SSH", "R8Q_USB_LINK_LOST",
                   "R8Q_USB_AUTO_RETURNED", "R8Q_USB_NETWORKD_OK"]
        with (patch.object(vm, "once") as once, patch.object(vm, "check_disk") as check,
              patch("builtins.print")):
            disk = Path("/work/disposable.ext4")
            once.return_value = "\n".join(markers)
            acceptance.usb_managed(disk)
            check.assert_called_once_with(disk)
            self.assertIn("r8q.usb_networkd", once.call_args.args[1].split())
            self.assertIn("usb-kernel", once.call_args.kwargs["kernel"].parts)
            self.assertNotIn("profile", once.call_args.kwargs)
            self.assertFalse(once.call_args.kwargs.get("ssh"))
            for marker in markers:
                once.return_value = "\n".join(item for item in markers if item != marker)
                with self.subTest(missing=marker), self.assertRaises(RuntimeError):
                    acceptance.usb_managed(disk)

    def test_wifi_needs_a_real_outage_and_a_cold_return(self):
        with (patch.object(vm, "once") as once, patch.object(vm, "check_disk") as check,
              patch("builtins.print")):
            regdb = "R8Q_REGDB_REFUSED\nR8Q_REGDB_OK\n"
            first = regdb + "R8Q_WIFI_SSH_OK\nR8Q_WIFI_DOWN\nR8Q_WIFI_REJOINED\nR8Q_WIFI_DONE\n"
            cold = regdb + "R8Q_WIFI_SSH_OK\nR8Q_WIFI_COLD_OK\nR8Q_WIFI_DONE\n"
            once.side_effect = [first, cold]
            disk = Path("/work/scratch.ext4")
            acceptance.wifi(disk)
            self.assertEqual(check.call_count, 2)
            for invocation in once.call_args_list:
                self.assertEqual(invocation.kwargs["root"], disk)
                self.assertNotIn("profile", invocation.kwargs)
                self.assertIn("r8q.wifi_test", invocation.args[1].split())
                self.assertFalse(invocation.kwargs.get("ssh"))
                self.assertIn("wifi-kernel", invocation.kwargs["kernel"].parts)
            for bad in ([cold, cold], [first, first],
                        [first.removeprefix(regdb), cold], [first, cold.removeprefix(regdb)],
                        [first.replace("R8Q_WIFI_DOWN", "disconnected?"), cold]):
                with self.subTest(logs=bad), self.assertRaises(RuntimeError):
                    once.side_effect = bad
                    acceptance.wifi(disk)

    def test_clock_uses_the_same_slow_rtc_twice_and_requires_a_new_sync(self):
        flags = "r8q.lab r8q.wifi_test r8q.clock_test r8q.clock_epoch=1893456000"
        args = vm.command(flags, kernel=Path(__file__))
        self.assertEqual(args[args.index("-rtc") + 1], "base=2029-12-31T20:00:00,clock=vm")
        for bad in (flags.split(" r8q.clock_epoch")[0], flags + " r8q.clock_epoch=1893456000"):
            with self.assertRaises(ValueError):
                vm.command(bad, kernel=Path(__file__))
        self.assertNotIn("-rtc", vm.command("r8q.wifi_test", kernel=Path(__file__)))
        self.assertNotIn("-netdev", args)
        regdb = "R8Q_REGDB_REFUSED\nR8Q_REGDB_OK\n"
        first = (regdb + "R8Q_CLOCK_BEHIND\nR8Q_CLOCK_SYNCED\nR8Q_WIFI_SSH_OK\n"
                 "R8Q_WIFI_DOWN\nR8Q_WIFI_REJOINED\nR8Q_WIFI_DONE\n")
        cold = (regdb + "R8Q_CLOCK_FLOOR\nR8Q_CLOCK_SYNCED\nR8Q_WIFI_SSH_OK\n"
                "R8Q_WIFI_COLD_OK\nR8Q_WIFI_DONE\n")
        with (patch.object(vm, "once") as once, patch.object(vm, "check_disk") as check,
              patch("builtins.print")):
            disk = Path("/work/scratch.ext4")
            once.side_effect = [first, cold]
            with patch("time.time", return_value=1893459600):
                acceptance.wifi(disk, clock=True)
            self.assertEqual(check.call_count, 2)
            for call in once.call_args_list:
                self.assertIn("r8q.clock_test", call.args[1].split())
                self.assertIn("r8q.clock_epoch=1893456000", call.args[1].split())
            for bad in ([first.replace("R8Q_CLOCK_BEHIND", ""), cold],
                        [first, cold.replace("R8Q_CLOCK_SYNCED", "")],
                        [first, cold.replace("R8Q_CLOCK_FLOOR", "R8Q_CLOCK_BEHIND")]):
                with self.subTest(logs=bad), self.assertRaises(RuntimeError):
                    once.side_effect = bad
                    acceptance.wifi(disk, clock=True)

    def test_tunnel_must_return_without_a_second_boot(self):
        markers = ["R8Q_REGDB_REFUSED", "R8Q_REGDB_OK", "R8Q_WIFI_SSH_OK",
                   "R8Q_WIFI_TUNNEL_OK", "R8Q_TMUX_WAITING", "R8Q_WIFI_DOWN",
                   "R8Q_WIFI_TUNNEL_DOWN", "R8Q_WIFI_JOB_ADVANCED", "R8Q_WIFI_REJOINED",
                   "R8Q_WIFI_TUNNEL_RECOVERED", "R8Q_TMUX_RESUMED", "R8Q_WIFI_DONE"]
        with (patch.object(vm, "once") as once, patch.object(vm, "check_disk") as check,
              patch("builtins.print")):
            once.return_value = "\n".join(markers)
            disk = Path("/work/scratch.ext4")
            acceptance.wifi(disk, tunnel=True)
            check.assert_called_once_with(disk)
            self.assertEqual(once.call_count, 1)
            self.assertIn("r8q.net_test", once.call_args.args[1].split())
            self.assertIn("r8q.wifi_test", once.call_args.args[1].split())
            self.assertFalse(once.call_args.kwargs.get("ssh"))
            for missing in markers:
                once.return_value = "\n".join(line for line in markers if line != missing)
                with self.subTest(missing=missing), self.assertRaises(RuntimeError):
                    acceptance.wifi(disk, tunnel=True)

    def test_fixed_virtual_disk_addresses_and_read_only_seed(self):
        with patch.object(vm, "WORK", LAB):
            args = vm.command("r8q.seed", kernel=LAB / "vm.py",
                              root=LAB / "bootstrap", profile=LAB / "seed")
        self.assertIn("virtio-blk-pci,drive=rootdisk,addr=0x3", args)
        self.assertIn("virtio-blk-pci,drive=seed,addr=0x4", args)
        self.assertTrue(any("id=seed,format=raw,readonly=on" in arg for arg in args))
        self.assertIn("root=/dev/vda", args[-1])

    def test_require_all_evidence_once_in_order(self):
        expected = ["R8Q_TUNNEL_OK", "R8Q_SSH_OK"]
        acceptance.require_markers("R8Q_TUNNEL_OK\r\ninterlude\r\nR8Q_SSH_OK\r\n", expected)
        for sample in ("", "R8Q_SSH_OK", "R8Q_TUNNEL_OK\nR8Q_SSH_OKAY",
                       "R8Q_SSH_OK\nR8Q_TUNNEL_OK", "R8Q_TUNNEL_OK\nR8Q_TUNNEL_OK\nR8Q_SSH_OK"):
            with self.subTest(sample=sample), self.assertRaises(RuntimeError):
                acceptance.require_markers(sample, expected)
