#!/bin/sh
# Fail if a lab radio or virtual USB controller could be confused with real hardware.
set -eu
out=${1:?Wi-Fi test build}
for flag in MAC80211_HWSIM MAC80211 CFG80211 RFKILL NET_NS CRYPTO_CCM CRYPTO_AES \
    CFG80211_REQUIRE_SIGNED_REGDB CFG80211_USE_KERNEL_REGDB_KEYS; do
    grep -qx "CONFIG_$flag=y" "$out/.config" || { echo "Missing Wi-Fi lab option $flag" >&2; exit 1; }
done
grep -qx 'CONFIG_LOCALVERSION="-r8q-wifi-lab"' "$out/.config"
if grep -qx 'CONFIG_USB_DUMMY_HCD=y' "$out/.config"; then exit 1; fi
echo 'Simulated wireless drivers and test suffix verified'
