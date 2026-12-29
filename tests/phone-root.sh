#!/bin/bash
# Check only a generated ext4 file. No loop device, mount or target credentials.
set -euo pipefail
disk=${1:?path to the staged ext4 image}
[[ -f $disk && ! -L $disk ]]
reader() { debugfs -R "$1" "$disk" 2>/dev/null; }
for path in /usr/lib/systemd/systemd /usr/sbin/sshd /usr/bin/git /usr/bin/gh /usr/bin/tmux \
        /usr/sbin/wpa_supplicant /usr/sbin/rfkill /usr/sbin/tailscaled /usr/bin/tailscale \
        /usr/local/bin/r8q-health /usr/local/libexec/r8q-{link,gadget,users,admin,radio}; do
    reader "stat $path" | grep -E 'Type: regular +Mode: +0755' >/dev/null
done
for name in r8q-{users,admin,radio,terminal,usb} tailscaled ssh systemd-networkd; do
    reader "stat /etc/systemd/system/multi-user.target.wants/$name.service" |
        grep 'Type: symlink' >/dev/null
done
for path in /r8q /etc/r8q-id /etc/r8q-operator.pub /etc/r8q-users-ready /etc/r8q-admin-ready \
        /etc/ssh/ssh_host_ed25519_key /etc/wpa_supplicant/wpa_supplicant-wlan0.conf \
        /var/lib/systemd/random-seed /var/lib/tailscale/tailscaled.state; do
    [[ -z $(reader "stat $path") ]] || { echo "Unexpected $path" >&2; exit 1; }
done
[[ -z $(reader 'cat /etc/machine-id') ]]
[[ $(reader 'cat /etc/hostname') == r8q-debian ]]
reader 'cat /etc/fstab' | grep -Eq '^UUID=[0-9a-f-]{36} / ext4 defaults,noatime,errors=remount-ro 0 1$'
reader 'cat /etc/ssh/sshd_config.d/00-r8q.conf' | cmp - /repo/config/etc/ssh/sshd_config.d/00-r8q.conf
echo 'Private base ready for a separate deployment. No operator identity, Wi-Fi secret or activation marker.'
