"""Synthetic Linux power supply class fixtures. No sysfs writes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import energy


class Power(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def supply(self, name, **values):
        path = self.root / name
        path.mkdir(exist_ok=True)
        for key, value in values.items():
            (path / key).write_text(str(value) + "\n")

    def sample(self, ms):
        return energy.observe(self.root, ms)

    def test_no_sensor_unknown_source_and_external_supply(self):
        self.assertIsNone(self.sample(0)["external_online"])
        self.supply("usb", type="USB", online="2")
        self.assertTrue(self.sample(0)["external_online"])  # programmable supply
        self.supply("ac", type="Mains", online="0")
        self.supply("usb", online="invalid")
        self.assertIsNone(self.sample(0)["external_online"])
        self.supply("usb", online="0")
        self.assertFalse(self.sample(0)["external_online"])

    def test_no_identifier_and_no_battery_power_inference_from_ac(self):
        self.supply("secret-name", type="Battery", status="Full", present=1, power_now=0,
                    energy_now=19430000, serial_number="secret-serial", capacity=100)
        self.supply("adapter", type="Mains", online=1)
        items = [self.sample(0), self.sample(60000)]
        self.assertNotIn("secret", json.dumps(items))
        self.assertEqual(items[0]["battery"]["energy_uwh"], 19430000)
        self.assertEqual(items[0]["battery"]["power_uw"], 0)
        report = energy.summarize(items, 60000)
        self.assertIsNone(report["average_battery_uw"])
        self.assertEqual(report["reason"], "external_power")

    def test_deliberate_discharge_only_and_distinct_charge_units(self):
        self.supply("a", type="Battery", status="Discharging", present=1, charge_now=42)
        self.supply("b", type="Battery", scope="Device", energy_now=80000)
        self.supply("dc", type="USB_PD", online=0)
        self.assertIsNone(self.sample(0)["battery"]["energy_uwh"])
        self.supply("a", energy_now=10000000)
        first = self.sample(0)
        self.supply("a", energy_now=9985000)
        next_sample = self.sample(30000)
        self.supply("a", energy_now=9970000)
        last = self.sample(60000)
        result = energy.summarize([first, next_sample, last], 30000)
        self.assertEqual(result["battery_drop_uwh"], 30000)
        self.assertEqual(result["average_battery_uw"], 1800000)
        for field, value in (("external_online", True), ("external_online", None),
                             ("battery", None), ("elapsed_ms", 0), ("elapsed_ms", 59000)):
            with self.subTest(field=field):
                bad = dict(next_sample, **{field: value})
                result = energy.summarize([first, bad, last], 30000)
                self.assertIsNone(result["average_battery_uw"])

    def test_missing_discontinuous_or_ambiguous_battery(self):
        self.supply("ac", type="Mains", online=0)
        self.supply("b", type="Battery", status="Discharging", present=1, energy_now=12000000)
        initial = self.sample(0)
        for reading in (12000000, 12000100, "10oops", -12):
            self.supply("b", energy_now=reading)
            self.assertIsNone(energy.summarize([initial, self.sample(60000)], 60000)["average_battery_uw"])
        self.supply("b", status="unexpected hardware identifier", capacity=120, temp="42 C")
        row = self.sample(0)
        self.assertNotIn("identifier", json.dumps(row))
        self.assertIsNone(row["battery"]["capacity_pct"])
        self.assertIsNone(row["battery"]["temperature_deci_c"])
        self.supply("other", type="Battery", present=1)
        self.assertIsNone(self.sample(0)["battery"])

    def test_live_sample_safe_by_default(self):
        snap = energy.observe()
        self.assertIn(snap["external_online"], (True, False, None))
        result = energy.summarize([snap], 60000)
        self.assertIsNone(result["average_battery_uw"])
        self.assertEqual(result["reason"], "snapshot")


if __name__ == "__main__":
    unittest.main()
