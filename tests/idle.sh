#!/bin/bash
# Compare compiled descriptions only. Never select an idle state or open a watchdog.
set -euo pipefail
board=$1
ref=$2
read_value() {
    fdtget -t "$1" "$tree" "$2" "$3"
}
expect() {
    local got
    got=$(read_value "$1" "$2" "$3")
    if [[ $got != "$4" ]]; then
        echo "$2 $3 expected '$4', observed '$got'" >&2
        exit 1
    fi
}
enabled() {
    local state
    state=$(fdtget -t s -d okay "$tree" "$1" status)
    [[ $state == okay || $state == ok ]] || { echo "$1 disabled" >&2; exit 1; }
}
timing() {
    expect u "$1" "$2"entry-latency-us "$3"
    expect u "$1" "$2"exit-latency-us "$4"
    expect u "$1" "$2"min-residency-us "$5"
}
for tree in "$board" "$ref"; do
    enabled /psci
    expect s /psci compatible arm,psci-1.0
    expect s /psci method smc
    for ((i=0; i<8; i++)); do
        printf -v cpu '/cpus/cpu@%x' "$((i * 256))"
        enabled "$cpu"
        expect s "$cpu" enable-method psci
    done
done
tree=$ref
wd=/soc/qcom,wdt@17c10000
enabled "$wd"
expect x "$wd" reg '17c10000 1000'
expect s "$wd" compatible qcom,msm-watchdog
expect x "$wd" interrupts '0 0 4 0 1 4'
expect u "$wd" qcom,bark-time 11000
expect u "$wd" qcom,pet-time 9360
cluster=/soc/qcom,lpm-levels/qcom,pm-cluster@0
enabled /soc/qcom,lpm-levels
enabled "$cluster"
level=$cluster/qcom,pm-cluster-level@1
enabled "$level"
expect s "$level" label llcc-off
expect x "$cluster" qcom,psci-mode-mask fff
expect u "$cluster" qcom,psci-mode-shift 4
expect x "$level" qcom,psci-mode c24
timing "$level" qcom, 3263 6562 9987
for group in 0 1; do
    cpus=$cluster/qcom,pm-cpu@$group
    enabled "$cpus"
    members=()
    for ((i=group*4; i<group*4+4; i++)); do
        printf -v cpu '/cpus/cpu@%x' "$((i * 256))"
        handle=$(read_value x "$cpu" phandle)
        members+=("$handle")
    done
    expect x "$cpus" qcom,cpu "${members[*]}"
    level=$cpus/qcom,pm-cpu-level@$((2*group+1))
    enabled "$level"
    expect s "$level" label rail-pc
    expect x "$level" qcom,psci-cpu-mode 4
    expect x "$level" qcom,is-reset ''
    expect x "$level" qcom,use-broadcast-timer ''
    if [[ $group == 0 ]]; then timing "$level" qcom, 360 531 3934
    else timing "$level" qcom, 702 1061 4488; fi
done
tree=$board
wd=/soc@0/watchdog@17c10000
enabled "$wd"
expect x "$wd" reg '0 17c10000 0 1000'
expect s "$wd" compatible 'qcom,apss-wdt-sm8250 qcom,kpss-wdt'
expect x "$wd" interrupts '0 0 1'
expect s /cpus/idle-states entry-method psci
cluster=/psci/power-domain-cpu-cluster0
level=/cpus/domain-idle-states/cluster-sleep-0
enabled "$cluster"
enabled "$level"
handle=$(read_value x "$level" phandle)
expect x "$cluster" domain-idle-states "$handle"
expect x "$level" arm,psci-suspend-param 4100c244
timing "$level" '' 3264 6562 9987
shared=$(read_value x "$cluster" phandle)
for ((i=0; i<8; i++)); do
    printf -v cpu '/cpus/cpu@%x' "$((i * 256))"
    domain=/psci/power-domain-cpu$i
    level=/cpus/idle-states/cpu-sleep-$((i/4))-0
    enabled "$domain"
    enabled "$level"
    handle=$(read_value x "$domain" phandle)
    expect s "$cpu" power-domain-names psci
    expect x "$cpu" power-domains "$handle"
    expect x "$domain" power-domains "$shared"
    handle=$(read_value x "$level" phandle)
    expect x "$domain" domain-idle-states "$handle"
    expect x "$level" local-timer-stop ''
    expect x "$level" arm,psci-suspend-param 40000004
    if ((i < 4)); then timing "$level" '' 360 531 3934
    else timing "$level" '' 702 1061 4488; fi
done
echo "R8Q_IDLE_REVIEW $ref. CPU timings match. Cluster entry and watchdog IRQs differ."
