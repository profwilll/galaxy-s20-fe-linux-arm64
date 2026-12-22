#!/bin/bash
set -euo pipefail
list=$(mktemp)
trap 'rm -f "$list"' EXIT
tar -tf "${1:?supply foreign stage tar}" > "$list"
grep -qx './debootstrap/debootstrap' "$list"
grep -q '/openssh-server_.*_arm64.deb' "$list"
grep -q '/systemd-sysv_.*_arm64.deb' "$list"
! grep -q '/ssh_host_.*key$' "$list" || { echo 'unexpected host key' >&2; exit 1; }
python3 "$(dirname "$0")/../tools/verify-debian.py" "$1"
echo 'Foreign bootstrap contains ARM64 packages and no SSH host identity'
