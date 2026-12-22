#!/bin/sh
# Contract for the separate experimental build, with clock writeback disabled.
set -eu
out=${1:?board lab output directory}
for flag in MFD_SPMI_PMIC RTC_CLASS RTC_HCTOSYS RTC_DRV_PM8XXX MAILBOX QCOM_IPCC \
    QCOM_AOSS_QMP QCOM_SMEM QCOM_SMP2P INTERCONNECT_QCOM_OSM_L3 QCOM_ICC_BWMON; do
    grep -qx "CONFIG_$flag=y" "$out/.config" || { echo "Missing board driver $flag" >&2; exit 1; }
done
grep -qx '# CONFIG_RTC_SYSTOHC is not set' "$out/.config"
grep -qx 'CONFIG_LOCALVERSION="-r8q-board-lab"' "$out/.config"
echo 'Experimental board kernel configuration passed'
