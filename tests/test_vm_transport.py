"""The pre-systemd transport tests stay inside an isolated virtual machine."""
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
    def test_no_network_interface_by_default(self):
        args = vm.command("r8q.usb_test", kernel=Path(__file__))
        self.assertIn("-nic", args)
        self.assertEqual(args[args.index("-nic") + 1], "none")
        self.assertNotIn("-netdev", args)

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
