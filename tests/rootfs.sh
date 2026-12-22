#!/bin/bash
# Inspect the unconfigured image without mounting it on the host.
set -euo pipefail
image=${1:?path to image}
[[ -f $image && ! -L $image ]]
check() { debugfs -R "$1" "$image" 2>/dev/null; }
# An unconfigured, generic Debian ARM64 stage with no host identity.
[[ $(check "cat /debootstrap/arch") == arm64 ]]
[[ $(check "cat /etc/hostname") == r8q-lab ]]
# PID 1 must survive dpkg replacing dash, the dynamic loader and glibc.
for helper in bootstrap seed; do
    [[ $(check "cat /r8q/$helper" | sed -n '1p') == '#!/r8q/busybox sh' ]]
done
[[ $(check "stat /r8q/bootstrap") == *"Mode:  0755"* ]]
[[ $(check "cat /r8q/offline-Packages" | grep -c '^Package: ') -eq $(wc -l </repo/lab/debian.sha256) ]]
[[ $(check "stat /r8q/seed") == *"Mode:  0755"* ]]
[[ $(check "stat /usr/bin/dash") == *"User:     0"* ]]
[[ $(check "stat /proc") == *"Type: directory"* ]]
[[ -z $(check "stat /etc/ssh/ssh_host_ed25519_key") ]]
e2fsck -fn "$image"
