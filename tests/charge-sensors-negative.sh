#!/bin/bash
# SPDX-License-Identifier: MIT
# Mutate private copies on the builder's tmpfs. No sysfs or device access.
set -euo pipefail
tmp=$(mktemp -d /tmp/r8q-sensors.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
board=/work/board-kernel/sm8250-samsung-r8q-headless.dtb
ref=/work/reference/candidate-06.dtb
pm=/soc/qcom,spmi@c440000/qcom,pm8150l@4
test_tree=$tmp/test.dtb
reject() {
    if python3 tools/charge_sensors.py "$1" "$2" "$ref" >"$tmp/log" 2>&1; then
        echo 'Unexpected sensor mapping accepted' >&2
        exit 1
    fi
    grep -Fq "$3" "$tmp/log" || { cat "$tmp/log" >&2; exit 1; }
}
cp "$board" "$test_tree"
fdtput -t s "$test_tree" /soc@0/geniqup@9c0000/i2c@980000 status okay
reject "$test_tree" "$ref" 'i2c@980000 status'
cp "$board" "$test_tree"
fdtput -c "$test_tree" /soc@0/spmi@c440000/pmic@4
reject "$test_tree" "$ref" 'changed SPMI devices'
cp "$ref" "$test_tree"
# A single space-delimited string looks like a string list in fdtget -ts output.
fdtput -t s "$test_tree" /soc/battery io-channel-names 'adc-temp adc-chg-temp adc-wpc-temp adc-usb-temp'
reject "$board" "$test_tree" 'io-channel-names'
cp "$ref" "$test_tree"
adc=$(fdtget -t x "$ref" "$pm/vadc@3100" phandle)
fdtput -t x "$test_tree" /soc/battery io-channels "$adc" 52 "$adc" 4d "$adc" 52 "$adc" 4f
reject "$board" "$test_tree" 'battery io-channels'
cp "$ref" "$test_tree"
fdtput -t x "$test_tree" /soc/thermal-zones/usb-therm thermal-sensors "$adc" 4d
reject "$board" "$test_tree" 'usb-therm thermal-sensors'
cp "$ref" "$test_tree"
fdtput -t x "$test_tree" "$pm/vadc@3100/camera_flash_therm@4d" reg 4f
reject "$board" "$test_tree" 'camera_flash_therm@4d reg'
cp "$ref" "$test_tree"
fdtput -t s "$test_tree" "$pm" status disabled
reject "$board" "$test_tree" 'pm8150l@4 status'
cp "$ref" "$test_tree"
fdtput -t u "$test_tree" /soc/battery battery,support_unknown_wpcthm 0
reject "$board" "$test_tree" 'support_unknown_wpcthm'
cp "$ref" "$test_tree"
fdtput -t u "$test_tree" /soc/battery battery,usb_temp_table_adc 1 2
reject "$board" "$test_tree" 'usb_temp_table'
cp "$ref" "$test_tree"
read -ra curve < <(fdtget -t u "$ref" /soc/battery battery,usb_temp_table_adc)
curve[0]=$((curve[0] + 1))
fdtput -t u "$test_tree" /soc/battery battery,usb_temp_table_adc "${curve[@]}"
reject "$board" "$test_tree" 'conversion tables differ'
echo 'R8Q_CHARGE_SENSOR_MUTATIONS_REJECTED'
