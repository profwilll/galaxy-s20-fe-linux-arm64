# Resume a local task after a planned restart

An SSH disconnection leaves the [development terminal](server.md#development-session)
running. After a reboot, systemd starts a fresh terminal. A job that needs
to survive the reboot can record its last verified Git revision and stage
on internal storage.

This manual check uses synthetic data and a new Git repository on the
[Debian phone](native-debian.md). It runs as `agent`, without an external
service, network request or scheduler. It leaves the decision to restart
with the operator. Only use an already planned, ordinary restart after
saving other work and checking the recovery path.

## Result on the SM-G780G/DS

The test ran across Debian boots 8 and 9 on 2026-12-29. It used the
internal ext4 volume and the unprivileged account. A separate same-boot
trial stopped before marking the task complete. After a normal systemd
restart, the SHA-256 digests of the database, WAL and Python source
matched their pre-restart values. The repository passed `git fsck`
and the saved commit matched its HEAD. SQLite returned the committed
`tested` stage, discarding the unfinished update. The resumed task
verified the calculation and committed one completed row. A second
resume attempt stopped without changing it. Both temporary projects
were removed after checking their contents.

## Save the tested revision

Start a fresh `sudo -iu agent` shell on the phone. Keep the directory
name printed on the first line privately. Use it for the second step.
The [SQLite write-ahead log](https://sqlite.org/wal.html) stays beside
the database. The test deliberately exits its own Python process with
the last update still in a transaction. The durable stage should remain
`tested`.

```sh
(
    set -eu
    umask 077
    test "$(id -un)" = agent
    cd "$HOME/work"
    test "$(findmnt -n -o SOURCE,FSTYPE -T .)" = "/dev/sda36 ext4"
    folder=$(mktemp -d r8q-resume.XXXXXXXX)
    printf '%s\n' "$folder"
    cd "$folder"
    export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
    git init -q -b main example
    printf 'print(19 + 23)\n' >example/answer.py
    test "$(python3 -I example/answer.py)" = 42
    git -C example add -- answer.py
    git -C example -c user.name=Test -c user.email=test@example.invalid \
        commit -qm "Record a verified calculation"
    python3 -I - <<'PY'
import os
import sqlite3
import subprocess
from pathlib import Path

head = subprocess.check_output(["git", "-C", "example", "rev-parse", "HEAD"], text=True).strip()
boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
db = sqlite3.connect("work.db")
mode = db.execute("PRAGMA journal_mode=WAL").fetchone()
assert mode == ("wal",)
db.execute("PRAGMA synchronous=FULL")
db.execute("CREATE TABLE work(id INTEGER PRIMARY KEY, rev TEXT, boot TEXT, stage TEXT)")
db.execute("INSERT INTO work VALUES(1, ?, ?, 'tested')", (head, boot))
db.commit()
db.execute("UPDATE work SET stage = 'finished' WHERE id = 1")
assert db.in_transaction
print("Saved tested. Leaving finished uncommitted.", flush=True)
os._exit(0)
PY
    test -s work.db-wal
    sync -f .
)
```

Check that the block succeeded. Do not move or delete individual files
from the test directory. If checking the file digests independently,
record them locally before restarting and compare them before opening
SQLite again.

## Resume from a new login

After the operator has restarted the phone, verify its host key,
`r8q-status` and `sudo -iu agent tmux has-session -t hub`. Open a fresh
`sudo -iu agent` shell and set `folder` to the directory name from the
first step. Use only the private test directory you created. The
[SQLite URI](https://sqlite.org/uri.html) uses `mode=rw` so a missing
database cannot be silently replaced by an empty one.

```sh
(
    set -eu
    umask 077
    test "$(id -un)" = agent
    cd "$HOME/work"
    test "${folder:?set folder first}" = "${folder##*/}"
    case "$folder" in r8q-resume.????????) ;; *) exit 1 ;; esac
    test -O "$folder" && test ! -L "$folder" || exit 1
    cd "$folder"
    test -f work.db && test ! -L work.db || exit 1
    test -d example && test ! -L example || exit 1
    export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
    git -C example fsck --strict --no-progress
    test -z "$(git -C example status --porcelain)"
    python3 -I - <<'PY'
import sqlite3
import subprocess
from pathlib import Path

head = subprocess.check_output(["git", "-C", "example", "rev-parse", "HEAD"], text=True).strip()
boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
db = sqlite3.connect("file:work.db?mode=rw", uri=True)
assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
with db:
    db.execute("BEGIN IMMEDIATE")
    (job,) = db.execute("SELECT id, rev, boot, stage FROM work").fetchall()
    if job[2] == boot:
        raise SystemExit("Same boot. Leave the checkpoint intact.")
    if job[3] == "finished":
        raise SystemExit("Already finished. No changes made.")
    assert job[0] == 1 and job[1] == head and job[3] == "tested"
    assert Path("example/answer.py").read_bytes() == b"print(19 + 23)\n"
    assert subprocess.check_output(["python3", "-I", "example/answer.py"]) == b"42\n"
    updated = db.execute("UPDATE work SET stage='finished' WHERE id=1 AND stage='tested'")
    assert updated.rowcount == 1
db.close()
with sqlite3.connect("file:work.db?mode=ro", uri=True) as check:
    assert check.execute("SELECT id,stage FROM work").fetchall() == [(1, "finished")]
print("New boot. Same commit. Verified 42. One completed job.")
PY
)
```

A successful first run confirms the new boot, unchanged commit,
expected answer and single completed job. The same-boot check should
stop without recording completion. Repeating a successful resume
should stop at `Already finished`. Remove the directory as `agent` after verifying
its name and contents. Keep raw logs and boot identifiers private.

This experiment covers a planned restart with a local transaction.
A power failure, recovery of a remote side effect or resuming a live
model request requires separate testing.
