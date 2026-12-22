#!/usr/bin/env python3
"""Match enabled DT nodes to exact built-in OF aliases. No probing or driver loading."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

# Pinned r8q paths, most-specific compatible and required built-in driver.
SOC = "/soc@0/"
PMIC = SOC + "spmi@c440000/pmic@0"
REQUIRED = {
    "/": ("samsung,r8q", None),
    "/reserved-memory/ramoops@9fa00000": ("ramoops", "ramoops"),
    "/smem": ("qcom,smem", "smem"),
    "/smp2p-adsp": ("qcom,smp2p", "smp2p"),
    "/smp2p-cdsp": ("qcom,smp2p", "smp2p"),
    "/smp2p-slpi": ("qcom,smp2p", "smp2p"),
    SOC + "cpufreq@18591000": ("qcom,sm8250-cpufreq-epss", "qcom_cpufreq_hw"),
    SOC + "interconnect@18590000": ("qcom,sm8250-epss-l3", "icc_osm_l3"),
    SOC + "mailbox@408000": ("qcom,sm8250-ipcc", "qcom_ipcc"),
    SOC + "phy@1d87000": ("qcom,sm8250-qmp-ufs-phy", "phy_qcom_qmp_ufs"),
    SOC + "phy@88e3000": ("qcom,sm8250-usb-hs-phy", "phy_qcom_snps_femto_v2"),
    SOC + "pmu@9091000": ("qcom,sm8250-llcc-bwmon", "icc_bwmon"),
    SOC + "pmu@90b6400": ("qcom,sm8250-cpu-bwmon", "icc_bwmon"),
    SOC + "power-management@c300000": ("qcom,sm8250-aoss-qmp", "qcom_aoss"),
    SOC + "rsc@18200000": ("qcom,rpmh-rsc", "qcom_rpmh"),
    SOC + "spmi@c440000": ("qcom,spmi-pmic-arb", "spmi_pmic_arb"),
    PMIC: ("qcom,pm8150", "qcom_spmi_pmic"),
    PMIC + "/adc@3100": ("qcom,spmi-adc5", "qcom_spmi_adc5"),
    PMIC + "/rtc@6000": ("qcom,pm8941-rtc", "rtc_pm8xxx"),
    PMIC + "/temp-alarm@2400": ("qcom,spmi-temp-alarm", "qcom_spmi_temp_alarm"),
    SOC + "thermal-sensor@c263000": ("qcom,sm8250-tsens", "qcom_tsens"),
    SOC + "thermal-sensor@c265000": ("qcom,sm8250-tsens", "qcom_tsens"),
    SOC + "ufshc@1d84000": ("qcom,sm8250-ufshc", "ufs_qcom"),
    SOC + "usb@a6f8800": ("qcom,sm8250-dwc3", "dwc3_qcom_legacy"),
    SOC + "usb@a6f8800/usb@a600000": ("snps,dwc3", "dwc3"),
    SOC + "watchdog@17c10000": ("qcom,apss-wdt-sm8250", "qcom_wdt"),
}


def aliases(blob):
    result = {}
    for record in blob.split(b"\0"):
        driver, sep, name = record.partition(b".alias=of:N*T*C")
        if sep and re.fullmatch(rb"[\w-]+", driver):
            name = name.removesuffix(b"C*")
            if re.fullmatch(rb"[\w,.+\-]+", name):
                result.setdefault(name.decode("ascii"), set()).add(driver.decode("ascii"))
    return result


def strings(raw):
    if raw == "-":
        return []
    data = bytes(int(cell, 16) for cell in raw.split())
    if not data.endswith(b"\0") or b"" in data[:-1].split(b"\0"):
        raise ValueError("Malformed DT string list")
    return data[:-1].decode("ascii").split("\0")


def scan(tree, index):
    def read(*args):
        return subprocess.check_output(["fdtget", *args], timeout=10, text=True).splitlines()

    pending = ["/"]
    nodes = {}
    ignored = 0
    while pending:
        path = pending.pop()
        status, names = read("-t", "bx", "-d", "-", tree, path, "status", path, "compatible")
        if strings(status) not in ([], ["ok"], ["okay"]):
            ignored += 1
            continue
        if compatible := strings(names):
            drivers = {driver for key in compatible for driver in index.get(key, ())}
            nodes[path] = {"compatible": compatible, "drivers": sorted(drivers)}
        pending.extend(path.rstrip("/") + "/" + child for child in read("-l", tree, path))
    return nodes, ignored


def verify(nodes, contract=REQUIRED):
    missing = []
    for path, (primary, driver) in contract.items():
        node = nodes.get(path)
        if (not node or node["compatible"][:1] != [primary] or
                (driver and driver not in node["drivers"])):
            missing.append(f"{path} ({primary}, expected {driver or 'board identity'})")
    if missing:
        raise ValueError("Unmet DT requirements\n" + "\n".join(missing))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help="expect gaps on the reference build")
    parser.add_argument("--json", action="store_true", help="include all paths, even without an alias")
    args = parser.parse_args()
    output = Path("/work/kernel" if args.baseline else "/work/board-kernel")
    dtb = output / "sm8250-samsung-r8q-headless.dtb"
    info = output / "modules.builtin.modinfo"
    nodes, ignored = scan(dtb, aliases(info.read_bytes()))
    count = sum(bool(row["drivers"]) for row in nodes.values())
    if args.json:
        digests = {name: hashlib.sha256((output / name).read_bytes()).hexdigest()
                   for name in (dtb.name, info.name, ".config", "arch/arm64/boot/Image")}
        print(json.dumps({"sha256": digests, "disabled_subtrees": ignored,
                          "matched": count, "nodes": nodes}, sort_keys=True, indent=2))
    else:
        print(f"{count}/{len(nodes)} active compatible nodes have a built-in alias, "
              f"{ignored} inactive subtrees excluded")
    verify(nodes)
    if not args.json:
        print(f"Board identity and {len(REQUIRED)-1} driver checks passed (static evidence only)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        sys.exit(str(exc))
