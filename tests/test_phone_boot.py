"""Offline negative controls for the CVJ1 packer. No firmware or keys needed."""
import gzip
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import phone_boot as boot


class Descriptor:
    def __init__(self, label, data):
        self.partition_name, self.data, self.flags = label, data, 0

    def encode(self):
        return self.data


class PrepareBoot(unittest.TestCase):
    def test_development_pair_preserves_non_boot_descriptors(self):
        same = [Descriptor(f"part-{n}", bytes([n])) for n in range(18)]
        old = Descriptor("boot", b"original")
        new = Descriptor("boot", b"development")
        reference = [old, *same]
        changed = [*reversed(same), new]
        boot.check_descriptors(reference, changed, [new])
        for invalid in ([*changed, new], changed[1:], reference, [*same],
                        [new, *same[1:], Descriptor("shift", b"different")]):
            with self.assertRaises(ValueError):
                boot.check_descriptors(reference, invalid, [new])
        with self.assertRaises(ValueError):
            boot.check_descriptors(reference, changed, [old])
        new.flags = 1
        with self.assertRaises(ValueError):
            boot.check_descriptors(reference, changed, [new])

    def test_image_embedded_config_and_memory_bounds(self):
        cfg = "".join(f"CONFIG_{f}=y\n" for f in boot.MANDATORY).encode()

        def image(config, size=100000):
            header = bytearray(64)
            header[56:60] = b"ARMd"
            struct.pack_into("<QQQ", header, 8, 524288, size, 10)
            return bytes(header) + b"Linux version 4.19.325-cip136-st20-r8q-debian+\0" + \
                b"IKCFG_ST" + gzip.compress(config) + b"IKCFG_ED"

        boot.check_kernel(image(cfg), cfg)
        for feature in ("TUN", "SECCOMP_FILTER", "USER_NS", "PID_NS", "NET_NS",
                        "NFT_COUNTER", "NFT_CHAIN_NAT_IPV4", "NFT_CHAIN_NAT_IPV6",
                        "NFT_MASQ_IPV4", "NFT_MASQ_IPV6"):
            missing = cfg.replace(f"CONFIG_{feature}=y\n".encode(), b"")
            with self.subTest(feature=feature), self.assertRaises(ValueError):
                boot.check_kernel(image(missing), missing)
        for c in (cfg + b"CONFIG_FW_LOADER_USER_HELPER=y\n",
                  cfg + b"CONFIG_SENSORS_A96T3X6_FORCE_FW_UPDATE=y\n"):
            with self.assertRaises(ValueError):
                boot.check_kernel(image(c), c)
        for data in (image(cfg, 73687041), image(cfg, 64), image(cfg)[:-1],
                     image(cfg + b"mixed"), image(cfg).replace(b"ARMd", b"oops")):
            with self.assertRaises(ValueError):
                boot.check_kernel(data, cfg)

    def test_compressed_input_bounds_and_archive_suffix(self):
        one = gzip.compress(b"x" * 1024)
        self.assertEqual(boot.unpack_gzip(one + b"suffix", 1024), (b"x" * 1024, b"suffix"))
        for payload in (one[:-1], one):
            with self.assertRaises(ValueError):
                boot.unpack_gzip(payload, 1023 if payload == one else 1024)
        for bad in (one, one + one):
            with self.assertRaises(ValueError):
                boot.check_rescue(bad, b"", b"")

    def test_private_paths_and_pins(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            item = parent / "input"
            item.write_bytes(b"sample")
            item.chmod(0o600)
            boot.private(item)
            boot.private(parent, True)
            self.assertEqual(boot.read(item, 6), b"sample")
            with self.assertRaises(ValueError):
                boot.read(item, 4)
            with self.assertRaises(ValueError):
                boot.read(item, 6, "0" * 64)
            link = parent / "link"
            os.symlink(item, link)
            with self.assertRaises(ValueError):
                boot.private(link)
            with self.assertRaises(ValueError):
                boot.read(link, 6)
            item.chmod(0o640)
            with self.assertRaises(ValueError):
                boot.private(item)
