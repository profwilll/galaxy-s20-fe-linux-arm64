#!/bin/bash
set -euo pipefail
root=${1:?staged root}
for file in usr/local/bin/{node,r8q-health} usr/{bin/tailscale,sbin/tailscaled}; do
    file -b "$root/$file" | grep -q 'ARM aarch64'
done
test -x "$root/etc/r8q/jobs/canary"
test -f "$root/etc/ssh/sshd_config.d/00-r8q.conf"
if [[ -x $root/etc/r8q/jobs/watchdog || -x $root/etc/r8q/jobs/workspace ]]; then
    test -L "$root/usr/local/bin/codex"
    test -x "$root/opt/clients/node_modules/.bin/codex"
    if [[ -x $root/etc/r8q/jobs/workspace ]]; then
        grep -Fxq 'PrivateNetwork=yes' "$root/etc/systemd/system/r8q-job@workspace.service.d/10-lab.conf"
        test ! -e "$root/etc/r8q/jobs/burst"
    else
        test -x "$root/etc/r8q/jobs/burst"
    fi
    test -x "$root/usr/local/libexec/r8q-lab-job"
    test -x "$root/usr/local/libexec/r8q-lab-codex"
    test ! -e "$root/etc/r8q/jobs/offline"
    test ! -e "$root/opt/clients/node_modules/@github"
elif [[ -e $root/opt/clients ]]; then
    for file in usr/local/bin/{supabase,ai-memory} opt/clients/node_modules/@vercel/vc-native-linux-arm64/bin/vercel; do
        file -b "$root/$file" | grep -q 'ARM aarch64'
    done
    for file in codex copilot vercel; do test -L "$root/usr/local/bin/$file"; done
    for file in codex copilot; do test -x "$root/opt/clients/node_modules/.bin/$file"; done
fi
if find "$root" \( -name 'ssh_host_*' -o -name '.env' -o -name '*.pem' -o -name 'auth.json' \) -print -quit | grep -q .; then
    echo 'Unexpected private file in guest profile' >&2
    exit 1
fi
echo 'Profile executables and identity exclusions verified'
