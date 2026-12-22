#!/bin/sh
# SPDX-License-Identifier: MIT
# QEMU exposes its UFS controller on PCI. This is a lab-only variant.
set -eu
out=${1:?expected UFS kernel directory}
grep -qx 'CONFIG_LOCALVERSION="-r8q-ufs-lab"' "$out/.config"
for flag in PCI PCI_HOST_GENERIC SCSI SCSI_UFSHCD SCSI_UFSHCD_PCI SCSI_UFS_QCOM \
    SCSI_UFSHCD_PLATFORM BLK_DEV_SD EFI_PARTITION DEVTMPFS; do
    grep -qx "CONFIG_$flag=y" "$out/.config" || { echo "Missing emulation option $flag" >&2; exit 1; }
done
echo 'Virtual UFS build verified'
