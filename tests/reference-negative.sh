#!/bin/bash
# Check that property mismatches really fail. Only alter scratch copies in tmpfs.
set -euo pipefail
out=${1:?reference directory}
profile=${2:-lineage}
[[ $profile == lineage || $profile == aucb ]]
tmp=$(mktemp -d /tmp/ref-test.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
cp "$out"/*.dtb "$out"/*.dtbo "$tmp/"
expect_failure() {
    if /repo/tests/reference.sh "$tmp" "$profile" >"$tmp/log" 2>&1; then
        echo 'A mismatched board description passed the test' >&2
        exit 1
    fi
    grep -Fq "$1" "$tmp/log"
}
overlay=kona-sec-r8q-eur-overlay-r03.dtbo
fdtput -t u "$tmp/$overlay" / qcom,board-id 8 6
expect_failure 'qcom,board-id expected 8 3, observed 8 6'
cp "$out/$overlay" "$tmp/"
tree=$tmp/candidate-03.dtb
wlan=$(fdtget "$tree" /__symbols__ wlan)
pins=$(fdtget -t u "$tree" "$(fdtget "$tree" /__symbols__ tlmm)" phandle)
fdtput -t u "$tree" "$wlan" wlan-en-gpio "$pins" 91 0
expect_failure "wlan-en-gpio expected $pins 90 0, observed $pins 91 0"
echo 'Mismatched board ID and WLAN enable pin rejected'
if [[ $profile == aucb ]]; then
    cp "$out/candidate-03.dtb" "$tree"
    fdtput -t u "$tree" "$wlan" qcom,bt-en-gpio "$pins" 76 0
    expect_failure 'Unexpected historical WLAN Bluetooth cross-reference'
    echo 'Rejected a cross-reference imported from the newer tree'
fi
