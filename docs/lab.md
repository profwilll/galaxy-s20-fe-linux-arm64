# Debian ARM64 virtual lab

The supported installation target for this stage is an isolated **QEMU virt**
machine. It has emulated Cortex-A76 CPUs, VirtIO devices, a PL011 serial
console and no Samsung peripherals. Test the same raw Linux Image with QEMU's
own device tree. Do not supply the handset DTB to QEMU.

## Build and test sequence

Use [the build prerequisites](build.md). Start in a clean checkout with about
15 GiB of free disk, 4 GiB of available RAM and time for TCG emulation.
Do not run overlapping lab targets in one checkout. The test limits the
[TCG translation cache](https://www.qemu.org/docs/master/system/invocation.html)
to 128 MiB. Full server tests expose 1,536 MiB to the guest. Docker accounts
for the emulation process and filesystem cache as well as guest RAM. On a
host with sufficient free memory, `LAB_MEMORY=2800m make vm-clients` gives
the container more headroom. Keep the host's other services in mind.

```sh
make builder
make test lint
make kernel
make early
make rootfs
make vm
# Optional ARM64 tools. The host needs Node.js 22 and npm 10.
make vm-clients MINUTES=30
```

The commands run locally. No target requires ADB. Kernel and rootfs steps are
explicit because both are expensive. The last two commands reuse the outputs.
A failed run exits nonzero. Look for `R8Q_EARLY_OK`, `R8Q_BOOTSTRAP_OK`,
`R8Q_SEED_OK` and finally `R8Q_VM_ACCEPTED` in the respective stages.

1. [debootstrap](https://manpages.debian.org/trixie/debootstrap/debootstrap.8.en.html)
   resolves a minbase plus the [package list](../lab/packages) using a
   [dated snapshot](https://snapshot.debian.org/archive/debian/20261220T000000Z/).
   A disposable Docker container unpacks the signed ARM64 archive. The host
   verifies each cached package against the [manifest](../lab/debian.sha256).
   The initial tar is trusted local build state. Do not import a third-party cache.
2. Fakeroot and mke2fs populate a sparse **file**. No loop device, host mount,
   host package install or binfmt registration is needed. QEMU runs Debian's
   second stage offline as ARM64. For the duration of that operation, the
   guest bind-mounts a short list of original, hash-checked package records
   over the large APT index. This makes repeated dependency walks cheaper
   under TCG. It unmounts and removes that list before finalizing the image.
   The resulting base has a locked root,
   no SSH host keys and an empty machine ID. It is an intermediate artifact.
3. A disposable copy receives a profile from a read-only virtual disk. The
   installer requires QEMU markers. It provisions one non-root user with a
   temporary SSH public key, creates a unique host key and enables the units.
   [Node](https://nodejs.org/dist/v22.23.3/) and
   [Tailscale](https://pkgs.tailscale.com/stable/) are pinned with SHA-256.
   The optional profile installs development clients as described in the
   [migration notes](hub.md). npm lifecycle hooks are disabled.
4. The test pins the guest host key offline, then uses OpenSSH from inside an
   unprivileged, network-isolated container. QEMU forwards only its loopback
   port 2222. No host port is published. Tailscale must remain at
   `NeedsLogin` in the normal server tests. The optional local control
   experiment below uses an isolated pair of test identities. None of the
   tests joins an external tailnet or contacts an AI service.
5. The first boot checks authentication and tooling. A deliberately failed
   non-root job must recover. A warm restart and a separate cold launch on
   the same virtual disk must preserve Git history, journal entries and job
   state. `MINUTES` adds one health and progress check per minute after the
   cold launch. Each observation verifies the boot ID, enabled and active
   units, the actual cgroup quotas, a single recovery, forward progress,
   journal freshness and TUN. A prolonged run measures progress under
   emulation only.

### Exercising Codex without an account

The clients profile runs [a temporary local provider](../lab/guest/codex-offline)
over the VM's loopback. It uses the
[custom provider settings](https://developers.openai.com/codex/config-reference/),
[streamed responses](https://developers.openai.com/api/docs/guides/streaming-responses/)
and [non-interactive mode](https://developers.openai.com/codex/noninteractive/).
The real CLI gets a fresh home, no credentials and the read-only sandbox.
The fixture sends a fixed tool call in a directory owned by the caller.
The shell first attempts to create a disposable file. Success here fails
the test. The fixture requires the denial marker and a random value read
from the challenge file in the matching tool result. The parent verifies
that the output file is absent and the CLI returned the expected message.
A negative test runs the same command in a normal writable directory.
This covers that one path and one attempted write.
The provider is deterministic. Model quality, external API access, usage
limits, provider authentication and production job permissions remain untested.

### Other local client checks

The operator runs [a separate test](../lab/guest/clients-local) on the same
isolated VM. It supplies an allowlisted environment and a temporary HOME,
without forwarding SSH or provider credentials. It verifies the following
local behaviors.

| Client | Required evidence |
| --- | --- |
| [GitHub CLI](https://cli.github.com/manual/gh_config_set) | Save and read back the disabled prompt preference. |
| [Vercel CLI](https://vercel.com/docs/cli/telemetry) | Disable telemetry in the disposable home, then read the persisted status. |
| [Supabase CLI](https://supabase.com/docs/guides/local-development/cli-workflows) | Initialize a local project, parse its configuration, create one empty timestamped migration. No database or Docker service runs inside the guest. |
| [AI Memory](https://github.com/akitaonrails/ai-memory/releases/tag/v2.6.0) | Bind a temporary service to loopback, write and read a random note, find its path by full-text search and stop the service. |

Copilot reports its version only. Account provisioning, outbound network,
repository access and provider integration require separate validation.

### Running the client under systemd

The optional clients profile also runs the [same fixture as a job](../lab/guest/agent-job)
with the `r8q-job@offline` template. Each completed tool loop advances a counter
using fsync and atomic replacement. The job waits four minutes before the
next task. Logs contain the counter and guest uptime. Each boot must produce
a fresh result with forward progress since the previous boot. The supervisor
must see zero unexpected restarts for this job. The separate canary still
has one intentional failure per boot. The service uses a private temporary
workspace for each task. The durable counter is kept in the state directory.
On failure only a small diagnostic category is logged by the wrapper.
The wrapper checks an existing counter before launching the client,
refuses a symlink or malformed count and uses a fresh temporary file for
each replacement. Tool launch errors and timeouts have fixed log labels.
A genuinely missing file is treated as first use. Independent backups
and idempotent tasks are still required. A crash or failed flush after a
remote action could result in another attempt at that action.

For the canary and the agent, the guest checks service-level
[cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) limits, OOM
events and blocked task creation. The agent observations also report peak
memory, peak task count, CPU time, throttled time and high/maximum memory
events. Summaries use peaks for the lifetime of the service on the cold
boot and counter differences over the measurement window. Guest CPU time
and wall time under TCG have different meanings.

The extended check schedules one observation per minute on the controller's
monotonic clock after the cold launch. Each sample checks guest and job
continuity, recent health records and a fresh RAM test. Stale or discontinuous
agent results, an overrun of a sampling period or too little progress fail the
run. The minimum is one new agent completion per full eleven minutes, allowing
for emulation and the tool timeout. A long observation starts only after all
three boots and the operator's separate CLI check pass.

### Summarize one complete observation

After `make rootfs`, capture one run per file. Keep both the full log and
any summaries private pending review. The following subshell stops on the
first failure.

```sh
(
    set -eu
    umask 077
    mkdir -p .local/work
    log=$(mktemp .local/work/agent-hour.XXXXXXXX)
    printf '%s\n' "$log"
    make vm-clients MINUTES=60 >"$log" 2>&1
    python3 tools/soak_report.py "$log"
)
```

The [summary tool](../tools/soak_report.py) expects a positive number of
minutes. It accepts the base and client profiles. It checks the boot order,
authentication, persistence markers, counts, elapsed time and final success
marker. It discards unrelated console text. Use `cold.agent_advance` for
completed supervised tasks **during** the observation. The final count also
includes the startup period. The operator's separate check is excluded from
both counters. `MemAvailable` estimates available RAM in the entire guest.
The report checks local output for consistency. It cannot establish the
origin of a log.

To exercise the [other kernel build](build.md#experimental-board-driver-build),
use `make vm-board-clients MINUTES=60` for the capture and
`python3 tools/soak_report.py --require-board "$log"` for analysis.
The parser requires three matching board releases in boot order, timing
measurements and cgroup readings for the client profile. Long runs must
also advance the health sample count consistently with the 100-second
gap limit. Older logs without telemetry are supported by the regular
parser for comparison.

New runs record timer age and gaps between consecutive guest health samples.
A gap over 100 seconds or non-increasing sample times fail the test. The first
record may arrive late during boot. A successful interval check cannot rule
out an earlier startup failure. Check the console logs as well. The reported
maximum gap covers the observed journal since the cold boot's first sample.
The advance counts additional timer records during the measured window.

The summary uses nearest-rank percentiles. `ram_us` covers the individual
4 MiB checks including the initial cold observation. `agent_ms` includes
each newly completed supervised CLI task once, including process startup,
the tool interaction and the durable checkpoint. It excludes the delay
between tasks. The unit of time is the VM's monotonic clock. Earlier logs
without these observations remain readable and omit the new measurements.

For a longer run, add `--hourly` to the summary command. It requires
complete client output with cgroup measurements and timing. Each row
groups up to 60 consecutive observation intervals. `minutes` and
`end_minute` are nominal counts since the cold baseline. Use
`cold.duration_s` for the measured duration. The first row covers the
samples after the baseline through minute 60. Later rows start with
the next interval, including a final partial hour when necessary.
Each newly recorded task contributes once. A row with no completions
has `agent_ms` set to `null`. A partial log is rejected while a test
is in progress.

See the [65-minute, 16-hour and 12-hour reports](measurements/README.md)
for complete examples, build revisions, resource limits and units.

## Recover a stalled agent and bound repeated failures

After `make rootfs` and `make board-kernel`, run `make vm-watchdog`.
The client prerequisites apply. The lab uses the same disposable SSH
and offline model fixtures as the supervised agent test. This profile
intentionally leaves one **test** unit failed until the VM shuts down.

* The [test job](../lab/guest/watchdog) runs under a dynamic user with
  the normal [resource limits](../config/etc/systemd/system/r8q-job@.service).
  A [drop-in](../lab/guest/watchdog.conf) selects
  [systemd service notifications](https://manpages.debian.org/trixie/systemd/systemd.service.5.en.html).
  It permits 450 seconds for startup. Only the main process can notify
  PID 1. The model client does not receive the notification socket.
* The job runs the real offline CLI, commits its first checkpoint and
  sends [readiness](https://manpages.debian.org/trixie/libsystemd-dev/sd_notify.3.en.html).
  It then deliberately stops sending heartbeats. The service watchdog
  expires after 30 seconds. Systemd terminates the process with SIGTERM
  and restarts it. A fresh process must complete a second verified task
  before sending readiness. It checks the durable counter every six
  seconds, sends heartbeats and proves liveness beyond a full interval.
* Before reporting readiness the second process also tests the same
  persistence routine on a **separate counter** in a
  [private temporary filesystem](https://manpages.debian.org/trixie/systemd/systemd.exec.5.en.html).
  It checks for one [tmpfs](https://docs.kernel.org/filesystems/tmpfs.html)
  mounted at the test path with exactly 1 MiB capacity. After recording
  the first count it reserves the rest of the volume. Writing the second
  count must fail with `ENOSPC`, leave the first count intact and leave no
  partial file. Closing the test allocation must allow a successful retry.
  Only this memory-backed volume is filled. The actual job state stays on
  its normal ext4 disk.
* An independent `burst` instance exits with code 42 at every start.
  The unchanged [unit start limit](https://manpages.debian.org/trixie/systemd/systemd.unit.5.en.html)
  must stop retries after five starts within 300 seconds.

Acceptance requires `UNIT_RESULT=watchdog` from PID 1, a single restart,
both checkpoint messages with different process IDs and the live message
from the current process. The burst job needs five distinct process IDs,
the manager's [start refusal](https://github.com/systemd/systemd/blob/v257.13/src/core/unit.c#L1811-L1827)
after the last launch, and the exact retry settings. On the pinned
systemd 257 build, the [service keeps its previous failure](https://github.com/systemd/systemd/blob/v257.13/src/core/service.c#L2074-L2100)
when the [new start is refused](https://github.com/systemd/systemd/blob/v257.13/src/core/service.c#L5443-L5455).
Expect `Result=exit-code`, `ExecMainStatus=42` and `NRestarts=5`.
The ordinary canary and timer must still advance. Look for
`R8Q_WATCHDOG_RECOVERED`, `R8Q_SPACE_RECOVERED`,
`R8Q_RESTART_LIMIT` and `R8Q_WATCHDOG_ACCEPTED`.

The drop-in is confined to the test instance. A production worker must
send heartbeats on verified progress, handle duplicate work and use
timeouts sized for its tasks. A service watchdog depends on a working
kernel and PID 1. This test never opens a hardware watchdog or changes
the workstation's service manager.

## Recover an edited Git project before marking work complete

After `make rootfs`, `make board-kernel` and the client prerequisites,
run `make vm-workspace`. It uses its own copy of the guest and two
separate QEMU launches. No workstation checkout, account or private key
is supplied to the worker.

1. A [systemd service override](../lab/guest/workspace.conf) places the
   dynamic worker in a [private network namespace](https://manpages.debian.org/trixie/systemd/systemd.exec.5.en.html).
   Only loopback may be up. The guest kernel can create a
   [fallback IPv6 tunnel](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/net/ipv6/sit.c#L1832-L1858)
   in each [network namespace](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/include/linux/netdevice.h#L732-L751).
   The worker accepts this optional `sit0` only with the expected link
   type, down state and no assigned addresses. It refuses other interfaces.
   The CLI connects to the same [local provider](../lab/guest/codex-offline) as the read-only test.
   This job selects [workspace-write](https://developers.openai.com/codex/config-reference/)
   for a fresh test checkout. Tool network access is disabled and the
   config excludes `/tmp` and `TMPDIR` as extra writable roots.
2. The [task](../lab/guest/workspace) has an off-by-one error in a sum
   of squares. A scripted provider asks the real Codex CLI to execute
   a failing Python test. It requires the result with the matching
   function call ID and a fresh random value before sending a second
   command. That command edits `task.py` and runs the test again.
   The provider requires the passing result for the second call. This
   is a deterministic tool test. No model chooses the correction.
3. The supervisor checks the exact files, original commit and working
   tree status. Only the expected text is copied into a separate project.
   The supervisor makes a baseline commit and one correction, verifies
   both versions and runs `git fsck`. It deliberately returns 75
   **after publishing the local directory and before writing the
   completion counter**. There is no Git remote.
4. systemd restarts the worker. It verifies the existing two commits,
   records one completion and stays active. The operator must observe
   one client invocation, two different worker PIDs, the exit status,
   one restart and the same Git revision before and after the failure.
5. A new QEMU process boots from the same disk. The worker checks the
   existing counter and project. The operator compares the revision
   to the previous boot journal and requires zero restarts on this boot.
   Both launches must shut down cleanly and pass ext4 checks.

Look for `R8Q_WORKSPACE_RECOVERED`, `R8Q_WORKSPACE_PERSISTED` and
`R8Q_WORKSPACE_ACCEPTED`. This covers one controlled process failure
with a known, local result. The separate [abrupt stop](#abrupt-guest-stop-during-a-database-update)
test covers an unexpected VM exit. A production job needs durable task
identities, independent output validation and reconciliation of remote
side effects before retrying.

## Test native development packages offline

Start with the pinned builder, `make kernel`, `make board-kernel` and
`make rootfs`. Each of the following targets starts a separate copy of
the base disk. The [loader](../tools/native_packages.py) retrieves only
the public, pinned package archives on the host. It allows a single
registry per format, verifies the digest and copies only expected regular
files into the disposable profile. No registry credential is needed.
Use the stock version pins and keep the lab free of private data.
The tests intentionally execute downloaded native code inside the VM.

```sh
make vm-native
make vm-python
```

The [controller](../lab/native.py) checks the kernel release, systemd,
SSH trust, TUN, memory and progress of the supervised job before and
after the workload. Run these targets separately. TCG can take many
minutes on older hosts. Only the VM's temporary operator account runs
the sample projects. The workstation has no project environments or
secrets mounted into the guest.

### Node.js extensions

The [npm test](../lab/guest/native-check.cjs) verifies SHA-512 in the
guest, performs a local install, checks the generated lock and runs
[`npm ci`](https://docs.npmjs.com/cli/v10/commands/npm-ci) again with
offline mode and lifecycle scripts disabled. It verifies the lock stays
unchanged and checks installed versions. [Two batches](../lab/native.json)
keep different versions of a package in distinct directories.

* Both batches compile a typed declaration with esbuild and the Next.js
  SWC binary, minify CSS, check rectangle bounds and query native Sharp
  and libvips capabilities.
* The first batch also parses JavaScript with Rollup, scans synthetic
  class names with the Tailwind CSS engine and computes a SQL aggregate
  in memory using the libSQL platform binding.
* Expect `R8Q_NPM_CI_A`, `R8Q_NATIVE_A`, `R8Q_NPM_CI_B`, `R8Q_NATIVE_B`
  and finally `R8Q_NATIVE_ACCEPTED`. The probe calls pinned platform
  bindings directly. Their internal interfaces can change. A full
  framework build and package lifecycle hooks remain separate tests.

### Python API

The [Python test](../lab/guest/python-check) creates an isolated
Python 3.13 virtual environment and uses
[pip hash checking](https://pip.pypa.io/en/stable/topics/secure-installs/)
with `--no-index`, a guest directory of pinned [wheels](../lab/python.lock),
and binary-only installation. It checks dependencies with `pip check`
and verifies every package version. The wheel set targets CPython 3.13
on Linux AArch64 with glibc. Other ABIs need new pins.

A local FastAPI service runs under Uvicorn with uvloop and httptools.
Only a socket bound to guest loopback is passed to the child. An HTTPX
client submits invalid and valid input and a four-byte multipart upload.
The service writes the sum of squares through 10,000 to a new SQLite file.
A fresh process must read the single expected row. The [Psycopg binary
implementation](https://www.psycopg.org/psycopg3/docs/basic/install.html)
must load libpq. The test never opens a PostgreSQL connection.

Expect `R8Q_PIP_OK`, `R8Q_PYTHON_EXTENSIONS_OK`, `R8Q_API_REQUESTS_OK`,
`R8Q_API_RESTART_OK` and `R8Q_PYTHON_ACCEPTED`. The loopback service
exits with the test. It does not install an API or expose a port on
the host.

## Logs and reproducibility

Inspect `.local/work/{early,debian-second-stage,seed,vm-warm,vm-cold}.log` locally,
alongside `debian-arm64.packages`, `kernel/builder.packages` and the hashes. Logs
can contain unique device and network details. Never publish them unreviewed.
Temporary VM disks and client keys are removed at the end of the test. A
forced host shutdown can leave files in the private working directory.

The build pins major inputs and captures manifests. Filesystem UUIDs, keys,
metadata and package post-install state vary. This snapshot is for isolated
testing. Apply and validate current security updates before connecting a
future machine. Never reuse lab identities or flash a virtual disk.

## Service behavior

- [SSH](https://manpages.debian.org/trixie/openssh-server/sshd_config.5.en.html)
  accepts a public key for `operator` only. The account can inspect logs.
  There is no default password, root login or automatic SSH-agent forwarding.
- `r8q-job@NAME.service` starts a root-owned executable in `/etc/r8q/jobs/NAME`
  as a [dynamic user](https://manpages.debian.org/trixie/systemd/systemd.exec.5.en.html).
  Jobs get a private persistent directory and capped resources. The template
  is disabled until explicitly instantiated. The lab's canary exits once on
  each new boot, then writes checkpoints. Exhausting the retry budget needs
  operator attention. Keep credentials outside unit files, Git and the journal.
- `r8q-health.timer` samples once per minute. The persistent journal has a
  64 MiB target and seven-day retention. The
  [pstore policy](https://manpages.debian.org/trixie/systemd/pstore.conf.5.en.html)
  requests external archiving and preserves original records during bring-up.
  Check `journalctl -b -1`, `journalctl -k`, `/sys/fs/pstore` and
  `/var/lib/systemd/pstore`. Protect exports as private crash data.
- The lab uses DHCP over VirtIO. The Wi-Fi networkd match needs working
  board power, firmware, interface naming and a separately provisioned,
  root-only wpa_supplicant profile. USB addressing requires a configured
  gadget. Neither networkd file enables the corresponding hardware.
- Do not copy lab-only units, the canary, test operator, virtual fstab,
  package masks or shutdown trigger to a physical server. The files in
  `config/` are candidates for review. Nothing is installed on the host.

## Recovery onto a second installation

After `make kernel` and `make rootfs`, run `make vm-restore`. This test is
separate from handset firmware recovery. Never use it with existing data.
The [controller](../lab/restore.py) uses two copies of the identity-free
base in sequence. It never opens the source workstation's repositories or
application databases.

1. Provision the first VM and establish SSH with a pinned host key. The
   [unprivileged test program](../lab/guest/restore-check) creates a random
   identifier in a Git commit and a synthetic SQLite job at step 10,000.
   The job stores that identifier and commit ID. With the database open
   and a nonempty WAL, the program takes a [SQLite online backup](https://sqlite.org/backup.html)
   and creates a [Git bundle](https://git-scm.com/docs/git-bundle).
2. Transfer only those two objects over SSH as a size-limited test payload.
   Record its SHA-256 in the controller. The payload stays on private
   container tmpfs. Stop the guest, verify its filesystem, remove the test
   disk copy and check that it is gone.
3. Provision a different system from the base. Check the host key changed,
   pin its new key, reject the old operator key and log in with a new one.
   Reject a truncated transfer before creating any destination, then send
   the complete payload through standard input.
4. Verify the bundle, clone locally and run [git fsck](https://git-scm.com/docs/git-fsck).
   Require SQLite integrity and a match between revision, random challenge,
   saved iteration and sum of squares. Resume to step 20,000 and compare
   with the closed-form sum. Publish the completed test folder by rename.
   Use another SSH session to reopen and verify the result. Check the
   second disk on clean shutdown.

The final marker is `R8Q_RESTORE_ACCEPTED`. Inspect
`.local/work/restore-source.log` and `.local/work/restore-replacement.log`
privately. The base, profile cache and controller are on the same build
host. This exercise demonstrates application-level transfer between guests.
It does not provide durable off-host backup, key escrow, uncommitted file
recovery, resilience to sudden power loss or recovery of Samsung firmware.

## Abrupt guest stop during a database update

After `make kernel`, `make board-kernel` and `make rootfs`, run
`make vm-interrupt`. It exercises an **abrupt VM termination** on a
single disposable ext4 copy in the isolated builder. Never use this
experiment on a phone, a running service or a real database.

1. [The controller](../lab/interruption.py) checks for a private disk
   copy, verifies the base installation and pins the guest host key.
   It confirms that services and a checkpointed job are running.
   It flushes the test program and its containing directories. It
   writes an identical control file without requesting a flush.
   This control is never executed. Its persistence is informational.
2. A [non-root writer](../lab/guest/transaction) in tmux commits a
   random value to [SQLite in WAL mode](https://sqlite.org/wal.html)
   using [synchronous FULL](https://www.sqlite.org/pragma.html#pragma_synchronous).
   It then updates the row and inserts 32 blobs without committing.
   A small page cache forces the log to grow. The fixture explicitly
   flushes the log and a size record while the transaction remains open.
3. A second connection must read the committed row, pass an integrity
   check and find that a write transaction is busy. Only then does the
   controller terminate its own QEMU child without a guest shutdown.
4. The controller requires the ext4 `needs_recovery` feature. It boots
   the same disk in a new VM for [journal replay](https://docs.kernel.org/filesystems/ext4/journal.html).
   It checks the host key, a changed boot ID, continued job progress,
   the test program's SHA-256, the persisted log length and the
   original committed value. It records the control file's state.
5. Require a new write, a WAL checkpoint, both expected rows after
   reopening and clean database and filesystem checks. Verify that
   the journal contains a successful job from the previous boot.
   The last marker is `R8Q_INTERRUPTION_ACCEPTED`.

The workstation and its page cache stay up. The test does not model a
controller losing power, write-cache behavior on UFS, a battery fault or
guaranteed persistence of every log line. Keep independent backups and
an external diagnostic channel.

## Virtual USB recovery channel

Build the normal kernel and Debian root first. Then run

```sh
make usb-kernel
make vm-usb
```

The [USB fragment](../kernel/usb-lab.config) creates a separate kernel
in `.local/work/usb-kernel`. It adds a simulated USB host and device
controller and host drivers for serial ACM and network NCM. The original
kernel remains available for normal tests. Never use this virtual build as
a phone kernel.

The [test](../lab/guest/usb-test) requires QEMU, an explicit kernel argument,
the dedicated build suffix, a read-only fixture disk and `dummy_udc.0`.
It runs before systemd on a temporary copy of the lab disk. It uses the
[Linux gadget configfs interface](https://docs.kernel.org/usb/gadget_configfs.html),
[standard function tests](https://docs.kernel.org/usb/gadget-testing.html)
and the [Linux composite example identifiers](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/usb/gadget/legacy/multi.c#L43-L44)
on a [kernel-internal loopback bus](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/usb/gadget/udc/dummy_hcd.c).
No physical USB device is attached or passed through.

- Send a serial marker from `ttyGS0` to `ttyACM0`. No serial login is exposed.
- Move the NCM host interface into its own network namespace. Check traffic
  in both directions across the virtual cable.
- Start a guest-only OpenSSH server on the NCM address. The isolated peer
  must pin its host key and complete a non-root memory check with temporary keys.
- Stop the test server, detach the gadget, power down and check the filesystem.

A [second boot under systemd](../lab/guest/usb-networkd) uses the same
disposable disk with no profile disk and no VirtIO NIC. The observer alone
configures an address manually. The server must receive its static address
from [the USB networkd file](../config/etc/systemd/network/20-r8q-usb.network).
The test checks the matching file with `networkctl`, three ping replies and
a non-root SSH RAM check with host key pinning. A temporary lab override
points the system SSH daemon at the observer's disposable public key.

The test unbinds the controller, verifies that the observer loses the host
interface and route, and rebinds it. It repeats the address and peer tests.
Both sshd and systemd-networkd must retain their process IDs. The guest
kernel command line disables predictable interface renaming. Check actual
device names before applying a network match to different hardware.

Expect `R8Q_USB_NETWORKD_OK` and then `R8Q_USB_ACCEPTED` after the final
filesystem check. Inspect `.local/work/usb-test.log` and
`.local/work/usb-networkd.log` privately. These tests cannot establish
SM8250 PHY support, Type-C switching, charging policy, hardware identifiers
or the behavior of a real host driver. A physical implementation must choose
appropriate USB identifiers and a reviewed power configuration before
enabling the gadget. For a separate diskless test, see
[early serial diagnostics](diagnostics.md#usb-serial-diagnostics-without-a-root-disk).

## Local Tailscale transport test

Run `make vm-tailnet` after `make kernel` and `make rootfs`. This optional test
uses two actual ARM64 tailscaled instances, two separate Linux network
namespaces and a private control server. It checks **OpenSSH over Tailscale**.
It does not use the Tailscale SSH product, the workstation's tailnet or a real
user account.

1. [The Go builder](../tools/tail-builder) requests the pinned Go 1.27.3
   linux/amd64 container and resolves [locked modules](../lab/tailnet/go.sum)
   through the public Go proxy with checksums enabled. Tests and the ARM64
   cross-build run without network access. The optional build needs about
   1 GiB for the Go cache plus the Docker image.
2. [The local fixture](../lab/tailnet/main.go) imports Tailscale v1.104.5's
   [testcontrol](https://github.com/tailscale/tailscale/tree/v1.104.5/tstest/integration/testcontrol)
   and DERP/STUN implementations under the upstream
   [BSD 3-Clause license](https://github.com/tailscale/tailscale/blob/v1.104.5/LICENSE).
   It refuses to start without the virtual machine identity and an explicit
   test flag. A fresh TLS certificate is pinned in the
   [single-region relay map](https://github.com/tailscale/tailscale/blob/v1.104.5/tailcfg/derpmap.go).
   Modules remain in the cache. No external binaries are distributed.
3. [The guest test](../lab/guest/tailnet-test) runs before systemd on a
   temporary disk. QEMU has no guest NIC and its container has no network.
   A veth pair provides a private underlay. The controller binds only the
   guest's test address. The test controller admits peers automatically.
   **Never expose it to an external network.**
4. Two temporary identities must reach Running, see each other and route
   peer traffic through `tailscale0`. A peer in the other network namespace
   pins the OpenSSH host key and runs a non-root RAM check. Then the server
   daemon restarts with its previous state in guest tmpfs. Peer reachability
   and SSH must return without another login. Both client states are discarded
   with the guest. The test checks connectivity through the overlay without
   requiring any particular direct or relayed path.

Expect `R8Q_TAILNET_ACCEPTED` after a clean shutdown and disk check. See the
private `.local/work/tailnet-test.log` for failures. Real identity provisioning,
access policy, key expiry, DNS, roaming, external relays and Internet outages
require separate testing on the final installation.

## Autonomous Wi-Fi on emulated radios

After building the base kernel and rootfs, run the following targets separately.

```sh
make wifi-kernel
make verify-regdb
make vm-wifi
```

This profile adds [mac80211_hwsim](https://docs.kernel.org/networking/mac80211_hwsim/mac80211_hwsim.html)
to a separate kernel under `.local/work/wifi-kernel`. The ARM64 VM has
no emulated Ethernet device, port forwarding or physical network adapter.
Frames cross two simulated radios. They cannot reach a nearby access point.
The [test service](../lab/guest/r8q-lab-wifi.service) creates a second
network namespace for the access point, DHCP server and SSH client.

Both wireless tests depend on `make verify-regdb`. Keep the bootstrap
archive in `.local/sources/debian-arm64.tar`. Recreate it with
`tools/bootstrap` if needed. The [verifier](../tools/verify-regdb) checks
the Debian Release signatures, ARM64 index length and hash, then the
[locked package](../lab/regdb.sha256) path and hash. The VM receives
[the upstream data and detached signature](https://packages.debian.org/trixie/all/wireless-regdb/filelist)
from the package and the accompanying ISC notice.

The built-in kernel attempts to find the database before the guest disk
is available. After boot the test requires a successful `iw reg reload`.
Only on the disposable disk, it truncates a **copy** of the signature and
expects [ENODATA from cfg80211](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/net/wireless/reg.c#L1078-L1094),
restores the intact signature and requires a successful reload.
`R8Q_REGDB_REFUSED` and `R8Q_REGDB_OK` must precede the SSH result.
Country selection and operation on physical radio hardware remain outside the test.

1. The [seed](../lab/guest/wifi-setup) generates a random WPA2 key on
   a disposable copy of the Debian disk. Both configuration files require
   mode 0600. It enables Debian's per-interface
   [wpa_supplicant](https://manpages.debian.org/trixie/wpasupplicant/wpa_supplicant.8.en.html)
   service. Only this VM profile tells sshd to trust a key from a temporary
   filesystem. No station credentials or observer private keys enter Git.
2. The station uses the [project networkd profile](../config/etc/systemd/network/30-r8q-wifi.network)
   without an interactive login. The [test](../lab/guest/wifi-test)
   requires a completed WPA2-PSK association with CCMP, a dynamic IPv4
   address, three replies and a non-root OpenSSH command with a pinned
   host key. The observer's route must cross its own WLAN interface.
3. The harness stops the access point. It requires loss of association
   and loss of peer reachability. After restarting the access point, the
   station must pass the same checks with the **same supplicant process**.
   The harness then shuts down the VM and checks the journaled ext4 disk.
4. A new VM process receives the same root disk, without the seed. It must
   repeat the network tests and find the previous reconnection in the
   persistent journal. The host checks the disk again. Look for
   `R8Q_WIFI_ACCEPTED` and the private logs `wifi-first.log` and `wifi-cold.log`.

The laboratory fixes interface names and uses a single 2.4 GHz channel.
This validates software behavior under emulation. The Galaxy still needs
radio power sequencing, the correct PCI device and board data, current
regulatory data for the deployment, physical range and interference tests, power management and
reconnection tests with a real network. Do not deploy these test files.

## Recover time after a cold start

After `make rootfs`, `make kernel` and `make wifi-kernel`, run
`make vm-wifi-clock`. Only this isolated profile unmasks and enables
[systemd-timesyncd](https://manpages.debian.org/trixie/systemd-timesyncd/systemd-timesyncd.service.8.en.html).
The [lab setup](../lab/guest/wifi-setup) supplies a single SNTP source and
clears the fallback list. There is no path to the public NTP pool or to
the workstation's time service. The guest clock is disposable.

1. The controller places the initial synthetic time one hour behind its
   own clock. It starts both VMs with the same stale RTC, four hours
   behind that reference. On first boot the guest must see the stale
   value before the access point starts (`R8Q_CLOCK_BEHIND`).
2. The [synthetic SNTP peer](../lab/guest/clock-source) binds only the
   simulated access point and responds to requests from the station.
   It uses the [NTP timestamp fields](https://www.rfc-editor.org/rfc/rfc5905#section-7.3)
   and advances a synthetic UTC value using monotonic time. The client
   must select this server, obtain a fresh synchronization and update
   `/var/lib/systemd/timesync/clock` within the expected interval.
3. After an outage, reconnection and orderly shutdown, a second QEMU
   process starts with the old RTC. Before network access, require a
   recovered clock at least as recent as the saved file mtime and no
   current-boot synchronization marker (`R8Q_CLOCK_FLOOR`).
4. On this launch, advance the synthetic source by another 30 minutes.
   Require a new reply, updated saved timestamp and a fresh
   `/run/systemd/timesync/synchronized` marker. Expect `R8Q_CLOCK_SYNCED`
   on each boot and `R8Q_WIFI_CLOCK_ACCEPTED` after the filesystem check.

A restored lower bound can be stale. Require trusted time before relying
on TLS or scheduled work. The fixture does not test an authenticated time
source, PMIC behavior, a real clock offset or RTC retention on a Galaxy.
Never use its SNTP responder as a time service.

## SSH through Tailscale across a Wi-Fi outage

With the base kernel, Wi-Fi kernel and Debian disk available, run
`make vm-wifi-tailnet`. This uses the same Go build as
[`make vm-tailnet`](#local-tailscale-transport-test). The additional
[guest script](../lab/guest/wifi-tunnel) requires both transport flags, a
QEMU board, the dedicated lab kernel, an active systemd Tailscale service
and no default route. Keep this profile in QEMU.

- The station obtains `192.168.78.2` by DHCP. A disposable controller and
  relay run on that address. The observer is inside the access point's
  network namespace. Its route to the controller has to use the simulated
  WLAN. No virtual Ethernet pair is present.
- The station's systemd service and the second daemon each use a fresh
  identity. They enroll with the local controller once. The lab compares
  their node IDs with the peer views, checks both routes over TUN and
  requires a pinned OpenSSH command through the tunnel.
- Before the outage an SSH client starts a detached tmux session as
  `operator`. A shell in a pane records its PID and waits for input.
  The SSH client exits and the host requires `R8Q_TMUX_WAITING`.
- When the access point stops, the observer must lose access to both
  addresses. The canary must complete another task while the station
  remains disconnected. The observer then checks direct SSH and SSH
  over Tailscale after automatic reassociation. The server's daemon PID
  and the pair of node IDs must match the earlier observations.
- A new SSH client on the tunnel sends input to that pane. The waiting
  shell must acknowledge it with its original PID (`R8Q_TMUX_RESUMED`).
  A missing session, early acknowledgment or new PID fails the test.
- The host checks marker order, shutdown and disk state. Expect
  `R8Q_WIFI_TAILNET_ACCEPTED`. The disposable disk and lab identities
  are discarded. The separate Wi-Fi profile covers the cold start.

This exercises tmux continuity across **separate** SSH connections.
Survival of an open TCP connection, public Internet routing, NAT traversal,
mobile power saving, ACLs and real tailnet enrollment remain untested.
Never expose the test controller to another network.
