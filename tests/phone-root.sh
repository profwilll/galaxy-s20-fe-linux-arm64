#!/bin/bash
# Check only a generated ext4 file. No loop device, mount or target credentials.
set -euo pipefail
disk=${1:?path to the staged ext4 image}
[[ -f $disk && ! -L $disk ]]
reader() { debugfs -R "$1" "$disk" 2>/dev/null; }
for path in /usr/lib/systemd/systemd /usr/sbin/sshd /usr/bin/git /usr/bin/gh /usr/bin/tmux \
        /usr/sbin/wpa_supplicant /usr/sbin/rfkill /usr/sbin/tailscaled /usr/bin/tailscale \
        /usr/local/bin/r8q-health /usr/local/libexec/r8q-{link,gadget,users,admin,power,radio,trial} \
        /usr/local/libexec/qrtr-ns /usr/local/bin/qrtr-lookup; do
    reader "stat $path" | grep -E 'Type: regular +Mode: +0755' >/dev/null
done
reader 'stat /usr/local/bin/r8q-status' | grep -E 'Type: regular +Mode: +0755' >/dev/null
reader 'cat /usr/local/bin/r8q-status' | cmp - /repo/tools/phone_status.py
reader 'cat /usr/local/libexec/r8q-wlfw' | cmp - /repo/src/wlfw.py
reader 'cat /opt/r8q/qrtr/LICENSE' | cmp - /work/physical/qrtr/LICENSE
for name in r8q-{users,admin,power,qrtr,wlfw,radio,terminal,usb} tailscaled ssh systemd-networkd; do
    reader "stat /etc/systemd/system/multi-user.target.wants/$name.service" |
        grep 'Type: symlink' >/dev/null
done
for path in /r8q /etc/r8q-id /etc/.r8q-trial-id /etc/r8q-operator.pub /etc/r8q-users-ready /etc/r8q-admin-ready \
        /etc/ssh/ssh_host_ed25519_key /etc/wpa_supplicant/wpa_supplicant-wlan0.conf \
        /usr/lib/firmware/wlan/qca_cld/wlan_mac.bin \
        /var/lib/systemd/random-seed /var/lib/tailscale/tailscaled.state; do
    [[ -z $(reader "stat $path") ]] || { echo "Unexpected $path" >&2; exit 1; }
done
[[ -z $(reader 'cat /etc/machine-id') ]]
[[ $(reader 'cat /etc/hostname') == r8q-debian ]]
[[ $(reader 'cat /etc/locale.conf') == LANG=C.UTF-8 ]]
reader 'stat /etc/default/locale' | grep -Fx 'Fast link dest: "../locale.conf"' >/dev/null
reader 'cat /etc/fstab' | grep -Eq '^UUID=[0-9a-f-]{36} / ext4 defaults,noatime,errors=remount-ro 0 1$'
reader 'cat /etc/ssh/sshd_config.d/00-r8q.conf' | cmp - /repo/config/etc/ssh/sshd_config.d/00-r8q.conf
reader 'cat /etc/sysctl.d/90-r8q.conf' | cmp - /repo/config/phone/90-r8q.conf
echo 'Private base ready for a separate deployment. No operator identity, Wi-Fi secret or activation marker.'
