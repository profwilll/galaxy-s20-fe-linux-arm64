#!/bin/sh
set -eu
out=$1
grep -qx 'CONFIG_LOCALVERSION="-r8q-timer-lab"' "$out/.config"
for flag in WATCHDOG WATCHDOG_SYSFS WATCHDOG_CORE I6300ESB_WDT PCI PCI_HOST_GENERIC PSTORE_CONSOLE; do
    grep -qx "CONFIG_$flag=y" "$out/.config" || { echo "Missing emulation option $flag" >&2; exit 1; }
done
grep -qx '# CONFIG_WATCHDOG_NOWAYOUT is not set' "$out/.config"
echo 'Virtual timer build verified'
