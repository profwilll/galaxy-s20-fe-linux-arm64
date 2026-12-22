"""Read a synthetic sysfs tree. Exercise only public labels from the board table."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PROBE = Path(__file__).resolve().parents[1] / "src/bindings"
TABLE = "samsung,r8q qcom,sm8250\n/soc@0/clock@1 qcom,clock\n"


class RuntimeLinks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.sys = Path(temp.name)
        self.tree = self.sys / "firmware/devicetree/base"
        self.node = self.tree / "soc@0/clock@1"
        self.node.mkdir(parents=True)
        (self.tree / "compatible").write_bytes(b"samsung,r8q\0qcom,sm8250\0")
        (self.node / "compatible").write_bytes(b"qcom,clock\0vendor,fallback\0")
        self.bus = self.sys / "bus/platform/devices"

    def inspect(self, table=TABLE):
        return subprocess.run(["sh", PROBE, self.sys], text=True, timeout=10, input=table,
                              capture_output=True)

    def expect(self, state):
        result = self.inspect()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "R8Q_NODE /soc@0/clock@1 " + state + "\n")

    def device(self, name):
        item = self.bus / name
        item.mkdir(parents=True)
        (item / "of_node").symlink_to(self.node)
        return item

    def test_binding_evidence_comes_from_the_node_link(self):
        self.expect("unseen")
        item = self.device("private-bus-identifier")
        self.expect("unbound")
        (item / "driver").symlink_to(self.sys / "missing")
        self.expect("unbound")
        (item / "driver").unlink()
        (item / "driver").symlink_to(self.sys / "bus/platform")
        self.expect("bound")
        other = self.device("other")
        self.expect("multiple 2 1")
        (other / "driver").symlink_to(self.sys / "bus/platform")
        self.expect("multiple 2 2")

    def test_missing_changed_and_disabled_device_tree_nodes(self):
        (self.node / "compatible").write_bytes(b"qcom,clock_v2\0qcom,clock\0")
        self.expect("mismatch")
        (self.node / "compatible").unlink()
        self.expect("mismatch")
        self.node.rmdir()
        self.expect("missing")
        self.node.mkdir()
        (self.node / "compatible").write_bytes(b"qcom,clock\0")
        (self.node / "status").write_bytes(b"ok\0")
        self.expect("unseen")
        (self.node.parent / "status").write_bytes(b"reserved\0")
        self.expect("disabled")

    def test_wrong_board_and_malformed_paths_stop_the_report(self):
        for table in (TABLE.replace("r8q", "another"), TABLE.replace(" qcom,sm8250", ""),
                      TABLE.replace("/soc@0", "/../private"), TABLE.replace("/soc@0", "relative"),
                      TABLE.replace("/soc@0", "/soc@0/."), TABLE.replace("/soc@0", "/soc@0/"),
                      TABLE.replace("clock@1", "clock@1/"), TABLE.replace("clock@1", "clock@1/."),
                      TABLE.splitlines()[0] + "\n"):
            with self.subTest(table=table):
                result = self.inspect(table)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
