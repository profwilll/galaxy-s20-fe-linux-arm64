#!/bin/sh
set -eu
dt=${1:?compiled headless DT}
[ "$(fdtget "$dt" / compatible)" = "samsung,r8q qcom,sm8250" ]
for addr in 5c00000 8300000 17300000; do
    node=/soc@0/remoteproc@$addr
    [ "$(fdtget "$dt" "$node" status)" = disabled ]
    if fdtget "$dt" "$node" firmware-name >/dev/null 2>&1; then exit 1; fi
done
[ "$(fdtget "$dt" /soc@0/pcie@1c00000 status)" = disabled ]
[ "$(fdtget "$dt" /soc@0/ufshc@1d84000 status)" = okay ]
[ "$(fdtget "$dt" /soc@0/usb@a6f8800/usb@a600000 dr_mode)" = peripheral ]
[ "$(fdtget -t x "$dt" /reserved-memory/ramoops@9fa00000 reg)" = "0 9fa00000 0 100000" ]
rtc=/soc@0/spmi@c440000/pmic@0/rtc@6000
[ "$(fdtget "$dt" "$rtc" compatible)" = qcom,pm8941-rtc ]
if fdtget "$dt" "$rtc" allow-set-time >/dev/null 2>&1; then exit 1; fi
echo "Headless DT preserves UFS, peripheral USB and reserved logs. DSPs and PCIe0 disabled."
