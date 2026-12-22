#!/bin/bash
# Probe the actual selected dependency tree. npm silently skips optional packages.
set -euo pipefail
dir=${1:?path to staged npm project}/node_modules
for package in @openai/codex-linux-arm64 @github/copilot-linux-arm64 @vercel/vc-native-linux-arm64; do
    test -f "$dir/$package/package.json" || { echo "Missing $package" >&2; exit 1; }
done
test -x "$dir/@vercel/vc-native-linux-arm64/bin/vercel"
for executable in codex copilot; do test -x "$dir/.bin/$executable"; done
test ! -d "$dir/@openai/codex-linux-x64"
test ! -d "$dir/@github/copilot-linux-x64"
echo 'Agent clients resolved for Linux ARM64'
