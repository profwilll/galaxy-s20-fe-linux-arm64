#!/bin/sh
set -eu
out=${1:?USB lab kernel}
for flag in USB_DUMMY_HCD USB_ACM USB_USBNET USB_NET_CDC_NCM USB_CONFIGFS_ACM USB_CONFIGFS_NCM NET_NS; do
    grep -qx "CONFIG_$flag=y" "$out/.config" || { echo "Missing USB lab flag $flag" >&2; exit 1; }
done
grep -qx 'CONFIG_LOCALVERSION="-r8q-usb-lab"' "$out/.config"
echo 'USB lab controller and both endpoint drivers verified'
