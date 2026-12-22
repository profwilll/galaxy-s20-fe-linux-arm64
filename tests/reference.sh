#!/bin/bash
# Observe two downstream reference candidates. These checks cannot select a handset DTBO.
set -euo pipefail
out=${1:?reference directory}
profile=${2:-lineage}
[[ $profile == lineage || $profile == aucb ]]
cd "$out"
query() {
    fdtget -t u "$tree" "$1" "$2"
}
symbol() {
    fdtget "$tree" /__symbols__ "$1"
}
match() {
    local value
    value=$(query "$1" "$2")
    if [[ $value != "$3" ]]; then
        echo "${1%/}/$2 expected $3, observed $value" >&2
        return 1
    fi
}
for revision in 03 06; do
    tree=kona-sec-r8q-eur-overlay-r$revision.dtbo
    match / qcom,board-id "8 $((10#$revision))"
    tree=candidate-$revision.dtb
    match / qcom,msm-id "356 131073"
    # Standard libfdt applies fragments. Top-level overlay ID metadata stays separate.
    match / qcom,board-id "0 0"
    wlan=$(symbol wlan)
    bt=$(symbol bluetooth)
    pins=$(query "$(symbol tlmm)" phandle)
    rail=$(query "$(symbol pm8150_s6)" phandle)
    match "$wlan" wlan-en-gpio "$pins 90 0"
    if [[ $profile == lineage ]]; then
        match "$wlan" qcom,bt-en-gpio "$pins 76 0"
    else
        # The historical WLAN node lacks this cross-reference. Check Bluetooth below.
        properties=$(fdtget -p "$tree" "$wlan")
        if grep -Fxq qcom,bt-en-gpio <<<"$properties"; then
            echo "Unexpected historical WLAN Bluetooth cross-reference" >&2
            exit 1
        fi
    fi
    match "$wlan" qcom,wlan-rc-num 0
    match "$wlan" vdd-wlan-dig-supply "$rail"
    match "$bt" qca,bt-reset-gpio "$pins 76 0"
    match "$bt" qca,bt-vdd-dig-supply "$rail"
    match "$(symbol pcie0)" qcom,target-link-speed 2
    [[ $(fdtget "$tree" "$wlan" compatible) == qcom,cnss-qca6490 ]]
    [[ $(symbol ufshc_mem) == /soc/ufshc@1d84000 ]]
    [[ $(fdtget "$tree" "$(symbol ufshc_mem)" status) == ok ]]
    bus=$(symbol qupv3_se0_i2c)
    [[ $bus == /soc/i2c@980000 && $(fdtget "$tree" "$bus" status) == okay ]]
    match "$bus" '#address-cells' 1
    match "$bus" '#size-cells' 0
    companion=$bus/max77705@66
    match "$companion" reg 102
    match "$bus/pca9468@57" reg 87
    match "$companion" max77705,irq-gpio "$(query "$(symbol pm8150l_gpios)" phandle) 11 1"
    match "$companion" interrupt-parent "$(query "$(symbol spmi_bus)" phandle)"
    match "$companion" interrupts "4 202 0 8"
    region=/reserved-memory/ramoops@9FA00000
    match "$region" reg "0 $((0x9fa00000)) 0 1048576"
    for field in console-size record-size pmsg-size ftrace-size; do
        match "$region" "$field" 262144
    done
    echo "Reference r$revision SoC, WLAN, UFS, power bus and ramoops checks passed"
done
if cmp -s kona-sec-r8q-eur-overlay-r03.dtbo kona-sec-r8q-eur-overlay-r06.dtbo; then
    echo 'Separate source revisions should retain distinct overlay metadata' >&2
    exit 1
fi
cmp candidate-03.dtb candidate-06.dtb
echo 'Distinct overlays produced matching merged reference files. No stock overlay selected.'
