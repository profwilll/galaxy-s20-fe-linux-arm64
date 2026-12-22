"""Stage one checked file on a previously identified USB transport."""
from contextlib import contextmanager
import hashlib
import re
import sys

from phone import adb


@contextmanager
def stage(target, binary, profile):
    if profile not in ("health", "runtime"):
        raise ValueError("Unknown test type")
    with binary.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    prefix = "/data/local/tmp/r8q-" + profile + "."
    temp = adb(*target, "shell", "mktemp -d " + prefix + "XXXXXXXX").decode().strip()
    if not re.fullmatch(re.escape(prefix) + r"[a-zA-Z0-9]{8}", temp):
        raise RuntimeError("Unexpected temporary directory. Inspect /data/local/tmp locally.")
    print("Temporary phone directory:", temp, file=sys.stderr, flush=True)
    remote = temp + "/payload"
    try:
        adb(*target, "push", str(binary), remote, timeout=240)
        if adb(*target, "shell", "sha256sum", remote, timeout=120).split()[:1] != [digest.encode()]:
            raise RuntimeError("Uploaded file hash differs. Refusing execution.")
        yield temp, remote
    finally:
        # Delete only this test's paths. Refuse to remove unrelated files.
        cleanup = f"rm -f {remote}"
        if profile == "runtime":
            cleanup += f" && rm -rf {temp}/runtime"
        try:
            adb(*target, "shell", f"{cleanup} && rmdir {temp} && test ! -e {temp}", timeout=120)
        except RuntimeError as error:
            raise RuntimeError(f"Cleanup unconfirmed. Inspect {temp} locally.") from error
        print("Temporary phone directory removed.", file=sys.stderr)
