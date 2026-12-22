#!/bin/bash
# SPDX-License-Identifier: MIT
# Mutate temporary DTB copies only. A similarly rated rail is not interchangeable.
set -euo pipefail
tree=$(mktemp /tmp/r8q-ufs-check.XXXXXXXX)
trap 'rm -- "$tree"' EXIT
base=/work/board-kernel/sm8250-samsung-r8q-headless.dtb
ref=/work/reference/candidate-03.dtb
hc=/soc@0/ufshc@1d84000
reject() {
    local out
    if out=$(/repo/tests/ufs-wiring.sh "$tree" "$1" 2>&1); then
        echo 'Unexpected UFS wiring accepted' >&2
        exit 1
    fi
    [[ $out == *"$2 differs"* ]] || { echo "$out" >&2; exit 1; }
}
cp "$base" "$tree"
fdtput -t u "$tree" "$hc" vccq-supply "$(fdtget -t u "$tree" /soc@0/phy@1d87000 vdda-pll-supply)"
reject board vccq-supply
cp "$ref" "$tree"
fdtput -t u "$tree" /soc/ufshc@1d84000 vcc-voltage-level 2496000 3008000
reject downstream vcc-voltage-level
cp "$base" "$tree"
fdtput -t u "$tree" "$hc" phys "$(fdtget -t u "$tree" "$hc" phandle)"
reject board phys
echo R8Q_UFS_WIRING_MUTATIONS_REJECTED
