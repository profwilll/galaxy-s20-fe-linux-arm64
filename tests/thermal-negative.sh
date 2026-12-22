#!/bin/sh
# Test private copies only, never adjust the built DTB or a live trip point.
set -eu
tree=${1:?headless dtb}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
check_rejected() {
    if python3 /repo/tests/thermal.py "$tmp/test.dtb" >"$tmp/result" 2>&1; then
        echo "Accepted invalid thermal fixture" >&2
        exit 1
    fi
    grep -q "$1" "$tmp/result"
}
cp "$tree" "$tmp/test.dtb"
fdtput -t s "$tmp/test.dtb" /soc@0/thermal-sensor@c263000 status disabled
check_rejected 'disabled device'
cp "$tree" "$tmp/test.dtb"
fdtput -t x "$tmp/test.dtb" /thermal-zones/cpu7-bottom-thermal/cooling-maps/map1 cooling-device 0 0 0
check_rejected 'cooling targets'
cp "$tree" "$tmp/test.dtb"
fdtput -t s "$tmp/test.dtb" /thermal-zones/cpu5-top-thermal/trips/cpu-crit type passive
check_rejected 'trip type'
echo 'Corrupted TSENS status, cooling phandles and critical trip type rejected'
