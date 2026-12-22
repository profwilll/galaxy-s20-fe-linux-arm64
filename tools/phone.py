#!/usr/bin/env python3
"""Read an allowlist of facts from one USB ADB transport. No unlock or flash API."""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys

PROPS = """
ro.product.model ro.product.vendor.model ro.boot.em.model ro.product.device
ro.product.name ro.board.platform ro.soc.model ro.product.cpu.abilist
ro.boot.revision ro.boot.dtb_idx ro.boot.dtbo_idx ro.bootloader ro.build.PDA
ro.build.version.release ro.build.version.sdk ro.build.version.security_patch
ro.boot.sales_code ro.csc.sales_code ro.boot.flash.locked ro.boot.vbmeta.device_state
ro.boot.verifiedbootstate ro.boot.veritymode sys.oem_unlock_allowed ro.boot.warranty_bit
ro.boot.kgstate ro.boot.rmm ro.multisim.simslotcount persist.radio.multisim.config
ro.boot.slot_suffix ro.build.ab_update ro.boot.dynamic_partitions ro.boot.bootdevice
ro.crypto.type
""".split()
CONFIG = """
ARM64 IKCONFIG_PROC PSTORE PSTORE_CONSOLE PSTORE_RAM PSTORE_PMSG DEVTMPFS
CGROUPS CGROUP_PIDS MEMCG USER_NS NAMESPACES NET_NS VETH TUN BRIDGE BPF_SYSCALL
SECCOMP_FILTER OVERLAY_FS EXT4_FS F2FS_FS SCSI_UFS_QCOM QCA_CLD_WLAN
USB_CONFIGFS USB_CONFIGFS_NCM USB_CONFIGFS_ACM
MACH_R8Q_EUR_OPEN MACH_R8Q_USA_SINGLE MACH_R8Q_KOR_SINGLE MACH_R8Q_CHN_OPEN
CNSS2 CNSS_QCA6390 MFD_MAX77705 CHARGER_MAX77705 CHARGER_PCA9468
FUELGAUGE_MAX77705 MUIC_MAX77705 CCIC_MAX77705
""".split()
FACTS = """
arch kernel selinux soc_id soc_revision cpus policy0_khz policy4_khz policy7_khz
mem_kib swap_kib data_kib data_available_kib data_fs wifi wlan_driver wlan_pci_id
qca6390_dir charger fuel_gauge battery_pct battery_deci_c pstore_readable
ramoops_node dt_board_id_readable
""".split()
BLOCKS = set("""
abl boot boot_a boot_b recovery cache dtbo dtbo_a dtbo_b super metadata userdata
vbmeta vbmeta_a vbmeta_b vbmeta_samsung xbl xbl_config persist efs sec_efs
modem modemst1 modemst2 misc logdump debug param prism optics sda sdb sdc sdd
""".split())
LOGICAL = {"system", "system_ext", "vendor", "product", "odm", "vendor_dlkm", "odm_dlkm"}
# Filter on the device before any values (especially Wi-Fi data) cross USB.
SCRIPT = 'for k in ' + " ".join(PROPS) + r"""; do
    printf '%s=%s\n' "$k" "$(getprop "$k")"
done
read_one() { printf '%s=%s\n' "$1" "$(cat "$2" 2>/dev/null)"; }
exists() { if [ -e "$2" ]; then echo "$1=yes"; else echo "$1=unknown"; fi; }
echo "arch=$(uname -m)"
echo "kernel=$(uname -r)"
echo "selinux=$(getenforce)"
read_one soc_id /sys/devices/soc0/soc_id
read_one soc_revision /sys/devices/soc0/revision
read_one cpus /sys/devices/system/cpu/present
for policy in policy0 policy4 policy7; do
    read_one "${policy}_khz" "/sys/devices/system/cpu/cpufreq/$policy/cpuinfo_max_freq"
done
awk '/^MemTotal:/ {print "mem_kib="$2} /^SwapTotal:/ {print "swap_kib="$2}' /proc/meminfo
df -k /data | awk 'NR==2 {print "data_kib="$2; print "data_available_kib="$4}'
awk '$2=="/data" {print "data_fs="$3}' /proc/mounts
ls -l /dev/block/by-name | awk '$(NF-1)=="->" {sub("^/dev/block/","",$NF); print "part="$(NF-2)" "$NF}'
awk '$4 ~ /^sd[a-z][0-9]*$/ {print "size="$4" "$3}' /proc/partitions
lpdump 2>/dev/null | awk '/^  Name: / {print "logical="$2}'
cmd wifi status 2>/dev/null | awk '
/^Wifi is connected/ {print "wifi=associated"}
/^Wifi is not connected/ {print "wifi=disconnected"}
/^Wifi is disabled/ {print "wifi=disabled"}'
echo "wlan_driver=$(basename "$(readlink -f /sys/class/net/wlan0/device/driver)")"
# PCI vendor and product numbers are shared across devices, unlike a MAC or serial.
pci=/sys/class/net/wlan0/device
vendor=$(cat "$pci/vendor" 2>/dev/null)
product=$(cat "$pci/device" 2>/dev/null)
printf '%s:%s\n' "${vendor#0x}" "${product#0x}" |
    tr A-F a-f | grep -E '^[a-f0-9]{4}:[a-f0-9]{4}$' | sed 's/^/wlan_pci_id=/'
exists qca6390_dir /vendor/firmware/qca6390
exists charger /sys/class/power_supply/max77705-charger
exists fuel_gauge /sys/class/power_supply/max77705-fuelgauge
read_one battery_pct /sys/class/power_supply/battery/capacity
read_one battery_deci_c /sys/class/power_supply/battery/temp
exists ramoops_node /sys/firmware/devicetree/base/reserved-memory/ramoops@9FA00000
if ls /sys/fs/pstore >/dev/null 2>&1; then echo pstore_readable=yes; else echo pstore_readable=no; fi
if cat /sys/firmware/devicetree/base/qcom,board-id >/dev/null 2>&1; then
    echo dt_board_id_readable=yes
else
    echo dt_board_id_readable=no
fi
"""


def idle_snapshot(lines):
    samples, flag = {}, None
    for line in lines:
        key, _, value = line.partition("=")
        if key == "lpm_sleep_disabled":
            flag = {"Y": True, "N": False, "0": False, "1": True}.get(value)
        if key != "idle_cpu" or not re.fullmatch(r"[0-7] [0-3](?: (?:[0-9]{1,20}|-)){4} [01-]", value):
            continue
        cpu, index, *counts, disabled = value.split()
        numbers = [None if item == "-" else int(item) for item in counts]
        if any(number is not None and number >= 1 << 64 for number in numbers):
            continue
        if disabled == "-" and numbers == [None] * 4:
            continue
        row = dict(zip(("usage", "time_us", "latency_us", "residency_us"), numbers))
        row["disabled"] = {"1": True, "0": False}.get(disabled)
        samples.setdefault(cpu, {})[index] = row
    return {"sleep_disabled": flag, "cpus": samples}


def adb(*args, stdin=None, timeout=30):
    try:
        result = subprocess.run(["adb", *args], input=stdin, capture_output=True,
                                timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("ADB unavailable or timed out") from error
    if result.returncode:
        raise RuntimeError("ADB failed. Check USB connection and authorization.")
    return result.stdout


def transport():
    lines = adb("devices", "-l").decode(errors="replace").splitlines()
    devices = [line.split() for line in lines if " usb:" in line]
    if len(devices) != 1 or devices[0][1] != "device":
        raise RuntimeError("Expected exactly one authorized USB device.")
    ids = [s.split(":")[1] for s in devices[0] if re.fullmatch(r"transport_id:[0-9]+", s)]
    if len(ids) != 1:
        raise RuntimeError("Use current Android SDK platform-tools with transport IDs.")
    return "-t", ids[0]


def stock_config(target):
    try:
        raw = adb(*target, "exec-out", "cat", "/proc/config.gz")
        lines = set(gzip.decompress(raw).decode("ascii", errors="replace").splitlines())
    except (RuntimeError, OSError, EOFError):
        return None
    flags = {}
    for key in CONFIG:
        flag = "CONFIG_" + key
        flags[key] = next((v for v in ("y", "m") if flag + "=" + v in lines), None)
        if f"# {flag} is not set" in lines:
            flags[key] = "n"
    return flags


def probe(target, *, include_idle=False):
    # Keep the identity checks used by the temporary runtime independent of the optional reader.
    script = SCRIPT.encode()
    if include_idle:
        script += (Path(__file__).resolve().parents[1] / "src/idle").read_bytes()
    response = adb(*target, "shell", "sh", "-s", stdin=script).decode(errors="replace")
    values, parts, sizes, logical = {}, {}, {}, set()
    for line in response.splitlines():
        key, _, value = line.partition("=")
        if key == "wlan_pci_id":
            if re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", value):
                values[key] = value
            continue
        if key in PROPS + FACTS and re.fullmatch(r"[a-zA-Z0-9_+.,/-]{1,120}", value):
            values[key] = value
        if key == "part" and re.fullmatch(r"[a-z0-9_]+ sd[a-z][0-9]*", value):
            name, block = value.split()
            if name in BLOCKS:
                parts[name] = block
        if key == "size" and re.fullmatch(r"sd[a-z][0-9]* [0-9]{1,16}", value):
            block, size = value.split()
            sizes[block] = int(size)
        if key == "logical" and value in LOGICAL:
            logical.add(value)
    required = {
        "ro.product.model": "SM-G780G", "ro.boot.em.model": "SM-G780G",
        "ro.product.vendor.model": "SM-G780G",
        "ro.product.device": "r8q", "ro.product.name": "r8qxx",
        "ro.board.platform": "kona", "ro.soc.model": "SM8250",
        "ro.multisim.simslotcount": "2", "persist.radio.multisim.config": "dsds",
        "arch": "aarch64",
    }
    mismatches = [name for name, expected in required.items() if values.get(name) != expected]
    if not re.fullmatch(r"G780G[A-Z0-9]{8,12}", values.get("ro.bootloader", "")):
        mismatches.append("ro.bootloader")
    if "ro.build.PDA" in values and not re.fullmatch(r"G780G[A-Z0-9]{8,12}", values["ro.build.PDA"]):
        mismatches.append("ro.build.PDA")
    if "arm64-v8a" not in values.get("ro.product.cpu.abilist", "").split(","):
        mismatches.append("ro.product.cpu.abilist")
    return {
        "schema": 1, "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target_candidate": not mismatches, "model_mismatches": mismatches,
        "flash_authorized": False,
        "properties": {k: values.get(k) for k in PROPS},
        "observations": {k: values.get(k) for k in FACTS},
        "partitions": {n: {"block": b, "kib": sizes.get(b)} for n, b in parts.items()},
        "logical": sorted(logical), "stock_config": stock_config(target),
        "idle": idle_snapshot(response.splitlines()) if include_idle else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["probe"])
    parser.parse_args()
    try:
        report = probe(transport(), include_idle=True)
    except (RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["target_candidate"] else 2


if __name__ == "__main__":
    sys.exit(main())
