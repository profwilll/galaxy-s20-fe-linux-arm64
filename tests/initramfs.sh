#!/bin/bash
set -euo pipefail
list=$(gzip -dc "${1:?archive}" | cpio -it --quiet)
# Only the following entries may be shipped. No firmware or authentication data.
diff -u <(printf '%s\n' bin bin/busybox bin/r8q-health bin/sh dev dev/console dev/null init proc sys) \
        <(printf '%s\n' "$list" | LC_ALL=C sort)
echo "Minimal diagnostics archive contents verified"
