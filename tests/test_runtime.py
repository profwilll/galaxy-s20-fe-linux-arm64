import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_phone import USB, VALID

ROOT = Path(__file__).resolve().parents[1]


class RuntimeTest(unittest.TestCase):
    def test_model_or_capacity_uncertainty_rejects_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "adb"
            fake.write_text("""#!/bin/sh
case "$*" in
'devices -l') echo "$USB" ;;
'-t 5 shell sh -s') cat >/dev/null; printf '%s' "$FACTS" ;;
'-t 5 exec-out cat /proc/config.gz') exit 1 ;;
*) touch "$FLAG"; exit 42 ;;
esac
""")
            fake.chmod(0o700)
            flag = Path(temp) / "unexpected-command"
            for facts in [VALID, VALID + "data_available_kib=200\n",
                          VALID.replace("SM-G780G", "SM-G781B") + "data_available_kib=9500000\n"]:
                with self.subTest():
                    ret = subprocess.run([sys.executable, ROOT / "tools/handset_runtime.py"],
                                         env=dict(os.environ, PATH=temp + ":" + os.environ["PATH"],
                                                  USB=USB, FACTS=facts, FLAG=str(flag)),
                                         capture_output=True, text=True, timeout=10)
                    self.assertEqual(ret.returncode, 2)
                    self.assertIn("before upload", ret.stderr)
                    self.assertFalse(flag.exists())

    def test_no_partial_toolchain_or_partial_workload_is_accepted(self):
        import contextlib
        import io
        sys.path.insert(0, str(ROOT / "tools"))
        from handset_runtime import results
        complete = b"""STEP=node
v22.23.3
STEP=python
Python 3.13.5
SQLITE_OK 3.46.1
STEP=git
git version 2.47.3
WORKLOAD_OK
STEP=gh
gh version 2.46.0
STEP=ai-memory
ai-memory 2.6.0
STEP=codex
codex-cli 0.179.0
STEP=tailscale
1.104.5
go version: go1.26.0
R8Q_RUNTIME_OK
"""
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            results(complete)
        self.assertNotIn("1.26.0", capture.getvalue())
        for marker in (b"v22.23.3", b"SQLITE_OK", b"WORKLOAD_OK", b"STEP=codex", b"R8Q_RUNTIME_OK"):
            with self.subTest(marker=marker), contextlib.redirect_stdout(capture), self.assertRaises(RuntimeError):
                results(complete.replace(marker, b""))

    def test_provider_versions_require_each_client(self):
        import contextlib
        import io
        sys.path.insert(0, str(ROOT / "tools"))
        from handset_runtime import results
        sample = b"""STEP=vercel
Vercel CLI 69.7.0
STEP=supabase
3.1.0
STEP=copilot
GitHub Copilot CLI 1.0.92.
R8Q_RUNTIME_OK
"""
        with contextlib.redirect_stdout(io.StringIO()):
            results(sample, providers=True)
            with self.assertRaises(RuntimeError):
                results(sample.replace(b"3.1.0", b""), providers=True)
