#!/bin/sh
# Contract for the lab build. These checks cannot identify a handset.
set -eu
out=${1:?provide kernel output directory}
dtb="$out/arch/arm64/boot/dts/qcom/sm8250-samsung-r8q.dtb"
test "$(fdtget "$dtb" / compatible)" = "samsung,r8q qcom,sm8250"
test "$(fdtget "$dtb" /reserved-memory/ramoops@9fa00000 compatible)" = ramoops
test "$(fdtget "$dtb" /soc@0/ufshc@1d84000 status)" = okay
test "$(fdtget "$dtb" /soc@0/usb@a6f8800/usb@a600000 dr_mode)" = peripheral
for flag in ARCH_QCOM SM_GCC_8250 PINCTRL_SM8250 INTERCONNECT_QCOM_SM8250 \
    REGULATOR_QCOM_RPMH PHY_QCOM_QMP_UFS SCSI_UFS_QCOM BLK_DEV_SD EXT4_FS \
    USB_DWC3_QCOM USB_CONFIGFS_NCM PHY_QCOM_USB_SNPS_FEMTO_V2 ATH11K_PCI TUN \
    CGROUPS MEMCG CGROUP_PIDS CGROUP_BPF DEVTMPFS TMPFS INOTIFY_USER \
    NAMESPACES USER_NS PID_NS NET_NS SECCOMP_FILTER BPF_SYSCALL PCI_HOST_GENERIC VIRTIO_PCI VIRTIO_BLK VIRTIO_NET SERIAL_AMBA_PL011_CONSOLE \
    THERMAL THERMAL_OF THERMAL_GOV_STEP_WISE CPU_FREQ_THERMAL ARM_QCOM_CPUFREQ_HW \
    QCOM_TSENS QCOM_SPMI_TEMP_ALARM PSTORE_CONSOLE PSTORE_RAM EFI_STUB; do
    grep -qx "CONFIG_$flag=y" "$out/.config" || { echo "Missing built-in $flag" >&2; exit 1; }
done
echo 'r8q DT and kernel configuration checks passed'
