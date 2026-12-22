#!/bin/bash
# Mutate only the emulated comparison inputs in private tmpfs.
set -euo pipefail
tmp=$(mktemp -d /tmp/idle-test.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
base=/work/board-kernel/sm8250-samsung-r8q-headless.dtb
ref=/work/reference/candidate-03.dtb
fail_if_accepted() {
    if /repo/tests/idle.sh "$1" "$2" >"$tmp/run.log" 2>&1; then
        echo 'Unexpected idle or watchdog data passed' >&2
        exit 1
    fi
    grep -Fq "$3" "$tmp/run.log"
}
tree=$tmp/mutated.dtb
cp "$base" "$tree"
fdtput -t x "$tree" /psci/power-domain-cpu0 domain-idle-states \
    "$(fdtget -t x "$tree" /psci/power-domain-cpu4 domain-idle-states)"
fail_if_accepted "$tree" "$ref" 'power-domain-cpu0 domain-idle-states'
cp "$ref" "$tree"
fdtput -t x "$tree" /soc/qcom,lpm-levels/qcom,pm-cluster@0/qcom,pm-cluster-level@1 qcom,psci-mode c25
fail_if_accepted "$base" "$tree" 'qcom,psci-mode'
cp "$base" "$tree"
fdtput -t x "$tree" /soc@0/watchdog@17c10000 interrupts 0 0 4
fail_if_accepted "$tree" "$ref" 'watchdog@17c10000 interrupts'
echo 'R8Q_IDLE_MUTATIONS_REJECTED'
