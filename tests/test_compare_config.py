"""Compare a narrow set of saved kernel switches. Never accept two unknowns as support."""
import json
from pathlib import Path
import tempfile
import unittest

from tools import compare_config as config


class ConfigTest(unittest.TestCase):
    def test_allowed_switches_only(self):
        flags = {key: "y" for key in config.CONFIG}
        flags["USB_CONFIGFS"] = "m"
        flags["DEVTMPFS"] = "n"
        lines = ["CONFIG_PRIVATE=private-value"] + [
            f"# CONFIG_{k} is not set" if v == "n" else f"CONFIG_{k}={v}" for k, v in flags.items()]
        result = config.compare(flags, lines)
        self.assertEqual(result["matching"], len(config.CONFIG))
        self.assertFalse(result["flash_authorized"])
        self.assertNotIn("private", json.dumps(result))
        flags["ARM64"] = "n"
        flags["TUN"] = None
        result = config.compare(flags, lines)
        self.assertEqual(result["different"], ["ARM64"])
        self.assertEqual(result["unknown"], ["TUN"])
        with self.assertRaises(ValueError):
            config.compare({**flags, "bogus": "value"}, lines)
        with self.assertRaises(ValueError):
            config.compare({**flags, "ARM64": "sensitive"}, lines)
        with self.assertRaises(ValueError):
            config.compare(flags, [*lines, "CONFIG_ARM64=m"])

    def test_unavailable_reference_is_inconclusive(self):
        result = config.compare({key: "y" for key in config.CONFIG}, [])
        self.assertEqual(result["matching"], 0)
        self.assertEqual(len(result["unknown"]), len(config.CONFIG))

    def test_only_digest_checked_defconfig(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory) / "config"
            f.write_text("CONFIG_ARM64=y\n")
            with self.assertRaises(ValueError):
                config.reference(f, "0" * 64)


if __name__ == "__main__":
    unittest.main()
