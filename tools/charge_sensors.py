#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the charging sensor gap between pinned r8q lab DTBs, entirely offline."""
import argparse
from pathlib import Path
import subprocess
import sys


class Tree:
    def __init__(self, file):
        self.file = file

    def read(self, node, prop, kind, default=None):
        fallback = ["-d", default] if default is not None else []
        command = ["fdtget", "-t", kind, *fallback, self.file, node, prop]
        return subprocess.check_output(command, text=True, timeout=10).strip()

    def cells(self, node, prop):
        return tuple(map(int, self.read(node, prop, "i").split()))

    def handle(self, node):
        value, = self.cells(node, "phandle")
        if value <= 0:
            raise ValueError(f"{node} invalid phandle")
        return value

    def expect(self, node, prop, value):
        if isinstance(value, str):
            # Preserve NUL boundaries. The ordinary string formatter joins entries with spaces.
            actual = bytes(int(cell, 16) for cell in self.read(node, prop, "bx").split())
            value = value.encode("ascii") + b"\0"
        else:
            actual = self.cells(node, prop)
        if actual != value:
            raise ValueError(f"{node} {prop} differs in {self.file.name}")

    def active(self, *nodes):
        for node in nodes:
            if self.read(node, "status", "s", default="okay") not in ("ok", "okay"):
                raise ValueError(f"{node} status disabled")


def check_board(dt):
    bus = "/soc@0/spmi@c440000"
    dt.expect("/", "compatible", "samsung,r8q\0qcom,sm8250")
    dt.active("/soc@0", bus)
    dt.expect(bus, "compatible", "qcom,spmi-pmic-arb")
    children = subprocess.check_output(["fdtget", "-l", dt.file, bus], text=True, timeout=10)
    if sorted(children.splitlines()) != ["pmic@0", "pmic@1"]:
        raise ValueError("Review changed SPMI devices before interpreting this comparison")
    for address in (0, 1):
        node = f"{bus}/pmic@{address}"
        dt.expect(node, "compatible", "qcom,pm8150\0qcom,spmi-pmic")
        dt.expect(node, "reg", (address, 0))
    dt.expect(bus + "/pmic@0/adc@3100", "compatible", "qcom,spmi-adc5")
    dt.expect("/soc@0/geniqup@9c0000/i2c@980000", "status", "disabled")
    print("Headless SPMI has PM8150 at 0/1. PM8150L at 4 is absent. Charger bus disabled.")


def tables(dt, battery):
    curves = {}
    for prefix in ("", "chg_", "wpc_", "usb_", "dchg_"):
        source = 3 if prefix == "dchg_" else 2
        dt.expect(battery, f"battery,{prefix}thermal_source", (source,))
        dt.expect(battery, f"battery,{prefix}temp_check_type", (1,))
        name = f"battery,{prefix}temp_table"
        adc = dt.cells(battery, name + "_adc")
        temp = dt.cells(battery, name + "_data")
        if (len(adc) != 23 or len(temp) != len(adc)
                or any(a >= b for a, b in zip(adc, adc[1:]))
                or any(a <= b for a, b in zip(temp, temp[1:]))):
            raise ValueError(f"{name} invalid lengths or ordering")
        curves[prefix] = (adc, temp)
    if curves[""] != curves["wpc_"]:
        raise ValueError("Shared channel has different conversion tables")
    return curves


def check_reference(dt):
    bus = "/soc/qcom,spmi@c440000"
    pm = bus + "/qcom,pm8150l@4"
    adc, monitor = pm + "/vadc@3100", pm + "/adc_tm@3500"
    battery = "/soc/battery"
    zones = "/soc/thermal-zones"
    dt.active("/soc", bus, pm, adc, monitor, battery, zones)
    dt.expect(pm, "reg", (4, 0))
    dt.expect(pm, "compatible", "qcom,spmi-pmic")
    dt.expect(adc, "compatible", "qcom,spmi-adc5")
    dt.expect(adc, "reg", (0x3100, 0x100))
    dt.expect(adc, "#io-channel-cells", (1,))
    dt.expect(monitor, "compatible", "qcom,adc-tm5")
    dt.expect(monitor, "reg", (0x3500, 0x100))
    dt.expect(monitor, "#thermal-sensor-cells", (1,))
    dt.expect(battery, "compatible", "samsung,sec-battery")
    dt.expect(battery, "battery,fuelgauge_name", "max77705-fuelgauge")
    dt.expect(battery, "battery,charger_name", "sec-direct-charger")
    dt.expect(battery, "battery,support_unknown_wpcthm", ())

    # Resolve the actual links in this DTB. Phandle values change between builds.
    provider, controller = dt.handle(adc), dt.handle(monitor)
    if provider == controller:
        raise ValueError("ADC and thermal monitor share a phandle")
    dt.expect(battery, "io-channel-names", "adc-temp\0adc-chg-temp\0adc-wpc-temp\0adc-usb-temp")
    dt.expect(battery, "io-channels", (provider, 0x52, provider, 0x4f, provider, 0x52, provider, 0x4d))
    dt.expect(monitor, "io-channels", (provider, 0x4d, provider, 0x52))
    for name, channel in (("usb", 0x4d), ("wpc", 0x52)):
        zone, sensor = f"{zones}/{name}-therm", f"{monitor}/{name}_therm"
        dt.active(zone, sensor)
        dt.expect(sensor, "reg", (channel,))
        dt.expect(zone, "thermal-sensors", (controller, channel))
        dt.expect(zone, "thermal-governor", "user_space")

    # Inherited labels also use the USB and charger numbers. Keep that ambiguity visible.
    for name, channel in (("usb_thm", 0x4d), ("chg_thm", 0x4f), ("wpc_thm", 0x52),
                          ("camera_flash_therm@4d", 0x4d), ("pa_therm2@4f", 0x4f)):
        node = f"{adc}/{name}"
        dt.active(node)
        dt.expect(node, "reg", (channel,))
        dt.expect(node, "label", name.split("@")[0])
    pin = pm + "/pinctrl@c000/wpc_thm/wpc_thm_default"
    dt.expect(pin, "pins", "gpio5")
    if dt.handle(pin) not in dt.cells(battery, "pinctrl-0"):
        raise ValueError("Missing WPC pin reference")
    return tables(dt, battery)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headless", type=Path)
    parser.add_argument("references", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        check_board(Tree(args.headless))
        baseline = None
        for ref in args.references:
            current = check_reference(Tree(ref))
            if baseline is not None and current != baseline:
                raise ValueError("Downstream conversion tables differ")
            baseline = current
            print(f"{ref.parent.name}/{ref.name} PM8150L, four names, three ADC inputs, two zones")
        print("R8Q_CHARGE_SENSOR_GAP_CONFIRMED. No charging or temperature calibration validated.")
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
