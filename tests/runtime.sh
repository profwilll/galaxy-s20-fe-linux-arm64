#!/bin/bash
# No customer home directory, keys, arbitrary scripts or unknown binaries in the bundle.
set -euo pipefail
archive=${1:?temporary runtime tar}
list=$(mktemp)
trap 'rm -f "$list"' EXIT
tar -tf "$archive" > "$list"
apps=(git gh python3.13 node codex tailscale ai-memory)
if [[ ${2:-dev} == providers ]]; then apps=(vercel supabase copilot); fi
for app in "${apps[@]}"; do
    grep -Fxq "runtime/bin/$app" "$list"
done
[[ $(grep -Ec '^runtime/bin/[^/]+$' "$list") == "${#apps[@]}" ]]
if grep -E '(^/|(^|/)\.\.?(/|$)|/\.ssh(/|$)|\.pem$|\.key$|/auth\.json$|/\.env|^runtime/home/)' "$list"; then
    echo "Refusing unexpected data in runtime" >&2
    exit 1
fi
echo "Runtime payload list passed"
