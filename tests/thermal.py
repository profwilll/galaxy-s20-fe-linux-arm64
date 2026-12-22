#!/usr/bin/env python3
"""Check the pinned SM8250 CPU cooling relationships on a compiled DTB."""
from pathlib import Path
import subprocess
import sys


def require(test, message):
    if not test:
        raise ValueError(message)


def check(tree):
    def fetch(path, field, kind="u", default=None):
        options = ["-d", default] if default else []
        args = ["fdtget", "-t", kind, *options, tree, path, field]
        return subprocess.check_output(args, timeout=10, text=True).strip()

    def words(path, field):
        return [int(cell) for cell in fetch(path, field).split()]

    def cell(path, field):
        value, = words(path, field)
        return value

    def enabled(path):
        require(fetch(path, "status", "s", "okay") in ("ok", "okay"), f"disabled device {path}")

    require(fetch("/", "compatible", "s") == "samsung,r8q qcom,sm8250", "unexpected platform")
    tsens = "/soc@0/thermal-sensor@c263000"
    epss = "/soc@0/cpufreq@18591000"
    for node, match in ((tsens, "qcom,sm8250-tsens"), (epss, "qcom,sm8250-cpufreq-epss")):
        enabled(node)
        require(match in fetch(node, "compatible", "s").split(), f"unexpected driver {node}")
    provider = cell(tsens, "phandle")
    clock = cell(epss, "phandle")
    require(cell(tsens, "#thermal-sensor-cells") == 1, "invalid thermal sensor specifier")
    handles = []
    for index, domain in enumerate((0, 0, 0, 0, 1, 1, 1, 2)):
        cpu = f"/cpus/cpu@{index * 256:x}"
        enabled(cpu)
        require(words(cpu, "qcom,freq-domain") == [clock, domain], f"frequency domain {cpu}")
        require(cell(cpu, "#cooling-cells") == 2, f"cooling cells {cpu}")
        handles.append(cell(cpu, "phandle"))
    require(len(set(handles)) == 8 and min(handles) > 0, "expected eight CPU phandles")
    zones = [(f"cpu{i}", i+1, handles[:4]) for i in range(4)]
    for side, start in (("top", 7), ("bottom", 11)):
        zones.extend((f"cpu{i+4}-{side}", start+i, handles[4:]) for i in range(4))
    for name, sensor, cpus in zones:
        zone = f"/thermal-zones/{name}-thermal"
        enabled(zone)
        require(words(zone, "thermal-sensors") == [provider, sensor], f"sensor for {name}")
        limits = []
        for index, trip in enumerate(("trip-point0", "trip-point1", "cpu-crit")):
            point = zone + "/trips/" + trip
            kind = "passive" if index < 2 else "critical"
            require(fetch(point, "type", "s") == kind, f"trip type for {name} {trip}")
            limits.append(cell(point, "temperature"))
            require(cell(point, "hysteresis") > 0, f"hysteresis for {name} {trip}")
            if kind == "passive":
                cooling = zone + f"/cooling-maps/map{index}"
                require(cell(cooling, "trip") == cell(point, "phandle"), f"trip link for {name}")
                targets = words(cooling, "cooling-device")
                require(len(targets) == 3*len(cpus) and targets[::3] == cpus,
                        f"cooling targets for {name} {trip}")
        require(0 < limits[0] < limits[1] < limits[2], f"trip order for {name}")
    print(f"DTB relationships checked for {len(handles)} CPUs, three EPSS domains and {len(zones)} zones")


if __name__ == "__main__":
    try:
        check(Path(sys.argv[1]))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
