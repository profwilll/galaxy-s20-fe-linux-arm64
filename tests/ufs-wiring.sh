#!/bin/bash
# SPDX-License-Identifier: MIT
# Inspect compiled UFS wiring without touching a device or changing voltages.
set -euo pipefail
tree=${1:?give compiled tree}
expect() {
    local value
    value=$(fdtget -t "$1" "$tree" "$2" "$3")
    if [[ $value != "$4" ]]; then
        printf '%s %s differs in %s\n' "$2" "$3" "$tree" >&2
        exit 1
    fi
}
enabled() {
    local value
    value=$(fdtget -d okay -t s "$tree" "$1" status)
    [[ $value == ok || $value == okay ]] || { echo "$1 disabled" >&2; exit 1; }
}
link() {
    local handle
    handle=$(fdtget -t u "$tree" "$3" phandle)
    [[ $handle =~ ^[1-9][0-9]*$ ]]
    expect u "$1" "$2" "$handle${4:-}"
}
supply() {
    local rail
    if [[ $mode == board ]]; then
        rail=/soc@0/rsc@18200000/regulators-0/$3
    else
        rail=$(fdtget -t s "$tree" /__symbols__ "$4")
        expect s "$rail" regulator-name "$4"
    fi
    enabled "$rail"
    link "$1" "$2-supply" "$rail"
    expect u "$rail" regulator-min-microvolt "$5"
    expect u "$rail" regulator-max-microvolt "$6"
}

mode=${2:?board or downstream}
clocks='core_clk bus_aggr_clk iface_clk core_clk_unipro'
lanes='ref_clk tx_lane0_sync_clk rx_lane0_sync_clk rx_lane1_sync_clk'
case "$mode" in
    board)
        hc=/soc@0/ufshc@1d84000
        phy=/soc@0/phy@1d87000
        expect x "$hc" reg '0 1d84000 0 3000'
        expect x "$phy" reg '0 1d87000 0 1000'
        expect s "$hc" compatible 'qcom,sm8250-ufshc qcom,ufshc jedec,ufs-2.0'
        expect s "$phy" compatible qcom,sm8250-qmp-ufs-phy
        expect s "$hc" clock-names "$clocks $lanes"
        link "$phy" resets "$hc" ' 0'
        expect s "$phy" reset-names ufsphy
        expect s "$hc" interconnect-names 'ufs-ddr cpu-ufs'
        ;;
    downstream)
        hc=/soc/ufshc@1d84000
        phy=/soc/ufsphy_mem@1d87000
        expect x "$hc" reg '1d84000 3000 1d90000 8000'
        expect x "$phy" reg '1d87000 e00 1d90000 8000'
        expect s "$hc" compatible qcom,ufshc
        expect s "$phy" compatible qcom,ufs-phy-qmp-v4
        expect s "$hc" clock-names "$clocks core_clk_ice $lanes"
        expect u "$hc" vcc-voltage-level '2504000 2950000'
        expect x "$hc" vcc-low-voltage-sup ''
        supply "$hc" qcom,vddp-ref-clk - pm8150_l6 1200000 1200000
        supply "$hc" qcom,vccq-parent - pm8150a_s8 1200000 1400000
        ;;
    *) exit 2 ;;
esac
enabled "$hc"
enabled "$phy"
link "$hc" phys "$phy"
expect s "$hc" phy-names ufsphy
expect u "$hc" interrupts '0 265 4'
expect u "$hc" lanes-per-direction 2
for name in vcc vccq vccq2; do expect u "$hc" "$name-max-microamp" 800000; done
supply "$hc" vcc ldo17 pm8150_l17 2496000 3008000
supply "$hc" vccq ldo6 pm8150_l6 1200000 1200000
supply "$hc" vccq2 smps4 pm8150_s4 1800000 1920000
supply "$phy" vdda-phy ldo5 pm8150_l5 880000 880000
supply "$phy" vdda-pll ldo9 pm8150_l9 1200000 1200000
echo "UFS controller, PHY and regulator references checked in $tree"
