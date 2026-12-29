# Validation record

Measurements from 2026-12-22, 2026-12-23 and 2026-12-29. The
[handset](hardware.md), the emulated ARM64 machine and the x86-64 build
host are three separate test environments. The VM tests use disposable
identities. Live GitHub, Codex and tailnet sessions belong to the
native handset. Raw logs and identifiers stay local.

| Question | Evidence |
| --- | --- |
| What ran on the phone? | [Native Debian](#native-debian-on-the-handset), [stock Android](#galaxy-s20-fe-with-stock-android-12) and [two returns from service modes](#physical-mode-rehearsal-and-two-returns-to-android) |
| Can the artifacts be rebuilt? | [Reproduction](#reproduction), [board drivers](#board-driver-experiment) and [storage checks](#ufs-regulator-checks-and-virtual-discovery) |
| What did the virtual server run? | [Server boots](#debian-13-server-under-qemu-virt), [Codex sessions](#one-hour-of-supervised-codex-tasks-under-arm64-emulation), [one verified edit](#verified-edit-and-recovery-after-a-local-commit) and [development packages](#offline-node-bindings-and-python-api) |
| How long did the supervised service run? | [16-hour and 12-hour trials](#extended-supervised-agent-runs) and [hourly measurements](measurements/README.md) |
| How did it handle failures? | [Watchdogs](#stalled-agent-and-bounded-restarts), [backup recovery](#restore-test-with-two-independent-installations) and [abrupt VM stop](#recovery-from-an-abrupt-vm-stop) |
| Did remote administration survive an outage? | [Physical Wi-Fi, SSH and Tailscale](physical-boot.md#unattended-server) and [simulated networks](#network-and-application-recovery-repeats) |

## Native Debian on the handset

The [physical boot log](physical-boot.md) covers the change from the
stock installation described below. The board kernel and a Debian 13.8
root on internal UFS reached systemd, Wi-Fi, NTP and SSH. Access
returned after a radio interruption, a terminated supplicant and
an ordinary reboot. With USB disconnected the phone accepted two new
SSH connections on battery, one through the local network and one
through the private tunnel.

The [server checks](server.md) include a real Git commit pushed from
ARM64 to GitHub and a signed-in Codex run. They also distinguish
the live model from earlier synthetic provider checks in QEMU.
See the [native build and API test](native-workload.md) and the
[independent SSH measurements](native-observation.md) for reproduction
on an installed handset.

## Galaxy S20 FE with stock Android 12

Three [read-only probes](../tools/phone.py) returned the same partition map.
The reported hardware matched SM-G780G / r8qxx, Android Verified Boot was
green and locked, and the kernel was 4.19.113-24784831. All executable tests
used the unprivileged USB debugging shell. The generated directories were
removed and their absence was checked after the tests.

| Measurement | Result |
| --- | --- |
| Samples, one per minute including both endpoints | 61 over 3,600.014 s, longest gap 60.021 s, uptime advanced 3,600 s |
| ARM64 RAM fill and readback | 61 × 4 MiB passed, median 3.269 ms, p95 3.623 ms, maximum 4.263 ms |
| MemAvailable | 3,153,180–4,126,296 KiB, eight online CPU cores at each observation |
| Highest readable CPU/SoC zone at each sample | 27.5–61.6 °C |
| Battery | 26.9–34.8 °C, 4.279–4.324 V, reported 100% throughout |
| Connectivity indicators | Wi-Fi associated and USB power present in all 61 records |
| Separate Wi-Fi reachability check | 10/10 replies from the workstation, min/mean/max 21.367/41.848/135.629 ms |

This was a light periodic check with other Android load uncontrolled. No stress
load, packet monitoring between samples or sustained power measurement was
performed. The RAM result counts repeated short operations. It does not cover
every memory cell. See the [acquisition commands](build.md) and
[trace analysis](diagnostics.md). A later single sample verified the refactored
staging and cleanup helper.

The [temporary Linux runtime](../lab/handset-runtime) completed a local
workflow on the phone's ARM cores. Node 22.23.3 produced `333383335000`.
Python 3.13.5 verified it, persisted it with SQLite 3.46.1, reopened the file
and checked integrity. Git 2.47.3 committed and recovered the source JSON.
The test reported `WORKLOAD_OK` and `R8Q_RUNTIME_OK`.

| Additional ARM64 executable | Version reported on stock Android |
| --- | --- |
| GitHub CLI | 2.46.0 |
| AI Memory | 2.6.0 |
| Codex CLI | 0.179.0 |
| Tailscale client | 1.104.5 |
| Vercel native client | 69.7.0 |
| Supabase CLI | 3.1.0 |
| GitHub Copilot CLI | 1.0.92 |

These are version checks. The first Copilot check exposed an interpreter
re-execution warning and a trailing punctuation issue in the result parser.
Both the corrected provider test and cleanup passed. No account was enrolled.
No SSH or Tailscale service was started on the phone. No Android setting,
boot partition, recovery image or firmware was changed.

### Physical mode rehearsal and two returns to Android

The owner confirmed the SM-G780G/DS retail label and operated the buttons
on the same test unit. The observer used Linux sysfs for USB enumeration.
It never initiated an Odin session. The device was idle between steps.

| Check | Observed evidence |
| --- | --- |
| Normal boot | Samsung USB `04e8:6860` and authorized ADB |
| Stock Recovery | Owner confirmed the Android Recovery menu and selected **Reboot system now**. ADB returned with 37 s uptime and Wi-Fi associated. |
| Download Mode | Owner confirmed the warning and the Downloading screen. USB changed to `04e8:685d`. The local account had read access and no write permission on the USB node. |
| Return from Download | USB returned to `04e8:6860`. Android reported boot complete with 36 s uptime, Wi-Fi associated and 10/10 ICMP replies to the workstation (36.278 ms mean). |

After each return, the bootloader was locked, Verified Boot remained green
and the complete probe property allowlist, kernel options, named partition
map and logical names matched the baseline. Android USB re-enumerated several
times before settling. A first read during a transition failed and succeeded
after reconnecting. These tests demonstrate physical access and two normal
returns to stock Android. No restore was attempted. The screen's account,
management and rollback details are kept private.

## Workstation power readings

During ARM64 emulation on the AC-powered workstation, the [Linux sampler](diagnostics.md#distinguish-battery-draw-from-wall-power)
collected six observations 12 seconds apart across 60 seconds. All six
showed external power, a full battery and zero reported battery power.
The tool correctly withheld a discharge estimate. A synthetic 30,000 µWh
decrease over one minute gave 1.8 W. These readings cannot establish an
energy saving at the wall.

## Reproduction

The stable Linux 6.18.70 release signature verified with the pinned key
`647F28654894E3BD457199BE38DBBDC86092693E`. See [the verification
procedure](build.md#inputs-and-outputs). A second build used a public
checkout at `843b1e8`, a fresh extraction of the same tarball and the same
compiler environment on the Lenovo. A bytewise comparison found all six
outputs identical. The machine used GCC 14.2.0-19cross1, binutils 2.44-3
and device-tree-compiler 1.7.2-2+b1. A separate rebuild of the Docker
environment using dated Debian archives matched all 267 package versions.

| Artifact | Bytes | SHA-256 prefix |
| --- | ---: | --- |
| Resolved kernel configuration | 188,963 | `a9dc8353ce96e895` |
| Raw ARM64 Image | 30,638,592 | `dc6ccebf0a84fb67` |
| Upstream r8q DTB | 111,954 | `93b7f379dfa1aaf7` |
| Headless DTB | 111,808 | `f42ece722aa1841c` |
| Diagnostic initramfs | 1,315,727 | `e0f8255c4c45e34c` |
| Static health utility | 663,544 | `e97e59a7988ebd24` |

The [full digest list](../lab/reproduction.sha256) is checked with
`make verify-artifacts`. A separate checkout at `6519151` fetched the
Debian packages again and installed the guest independently. The second
stage completed in about 1,285 guest seconds. Its manifest was byte-identical
to the first, with SHA-256 prefix `8b838089c9664b31`. It also passed the
identity, ext4 journal and filesystem checks. Filesystem metadata and
per-instance secrets vary. These tests do not establish bitwise identity
of virtual disks or equivalence on other build hosts.

A third kernel build from a public checkout at `de66724` used a fresh
kernel download, verified release signature and the snapshot builder.
The cross-build, diskless boot and simulated panic evidence passed in
5,224 seconds on a CPU-limited host. The six binary and configuration
digests, builder manifest and independently installed Debian manifest
passed `make verify-artifacts` (eight comparisons).

### Historical kernel configuration and memory

The [two-source build](research/lineage-dt.md#compare-a-historical-419113-source-tree)
produced distinct AUCB r03 and r06 overlay files. Both merged DTBs in
that historical tree had SHA-256
`8a5e0704af3bae7b970daaf474b520fbec0d26a41b53397f65da84d346cd0587`.
DTC reported 355 warnings for the base, 726 and 728 for the overlays
and 328 per merged tree. The LineageOS digests were reproduced separately.
Mutating a board ID or WLAN enable pin failed the checks in each tree.
Adding a newer Bluetooth cross-reference also failed in the older tree.

The [configuration comparison](research/lineage-dt.md#check-a-saved-stock-configuration)
matched all 38 selected switches in the post-rehearsal Android report
against the historical EUR defconfig. Despite that match, the historical
tree reserves 69,210,112 bytes outside the newer fixed ranges. LineageOS
reserves 81,920 bytes outside the older ranges. The dynamic WLAN request
also changed. Neither set of ranges can establish the actual firmware
handoff. The mirror's provenance and the exact CVJ1 trees remain unverified.

### Synthetic AP and device-tree selection

The [direct AP comparison](hardware.md#read-the-two-inputs-directly-from-an-ap-archive)
used a disposable tar with an MD5 footer, Android v2 test header, a public
Kona 2.1 DTB and four deliberately ordered overlays inside standard LZ4
frames. Selecting DTB 0 and DTBO 3 gave the same merged SHA-256 and reserved
RAM differences as merging the public r06 reference directly. This check took
103 seconds under a half-CPU limit. The input archive remained byte-identical.
No extra file appeared beside it. The tests also reject mismatched digests,
variant names, truncation, oversized members and concatenated frames. The [physical release](physical.md) was checked
separately. Bootloader fixups remain unverified.

### Partition capacity checks

The same 12 selected sizes were present in the original phone report and
both reports after the physical mode checks. Synthetic CSC archives tested
the [size comparison](recovery.md#read-a-csc-partition-table-without-applying-it),
including a layout with all 12 sizes matching that still returned
`disposition: stop`. Wrong model, non-green state, missing partition,
ambiguous name, changed size and unknown block count were tested separately.

The reader was also run directly on three upstream [PIT test fixtures](https://github.com/topjohnwu/samloader-rs/tree/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/test-data)
for unrelated devices. A14M, M3 and Q7MQ yielded 57, 20 and 136 entries.
All reported a 256 or 512 byte unparsed suffix. M3 exposed nonzero padding
in four names. Q7MQ repeated three names outside the selected set. All
three stopped with differences. These are negative controls only. The later [physical read](physical.md)
matched the header and 87 entries of the original G780G CSC.
No PIT file is distributed here.

## Diskless Linux 6.18.70 under QEMU

The cross-compiled Image booted on QEMU virt. The virtual serial console
showed `R8Q_BOARD=qemu`, `R8Q_PSTORE_MOUNTED`, a 4 MiB AArch64 memory
check and `R8Q_EARLY_OK`. A separate controlled crash and one warm restart
produced `R8Q_PREVIOUS_PANIC_FOUND`, `R8Q_PREVIOUS_CONSOLE_FOUND` and
`R8Q_PSTORE_TEST_OK`. The early archive deliberately has no Wi-Fi regulatory
database, so a missing `regulatory.db` warning is expected. No wireless device
was tested in that guest. See [diagnostics](diagnostics.md).

The two DTBs were checked offline. The headless one preserved the UFS
configuration, USB peripheral mode and reserved ramoops region, with three
DSPs disabled. Neither Samsung DTB was used to boot the QEMU virt machine.

### Reset evidence from a virtual timer

The [diskless watchdog test](diagnostics.md#recover-from-a-missed-heartbeat-in-a-diskless-vm)
used a separate ARM64 kernel with Image SHA-256
`a39d9e863b2097ef960c742e750409824ebd9d700c54ccf1bbf1f1e720f4716a`.
The first test assumed that the watchdog class device had a symlink to
the PCI parent. That link was missing and the guest powered off without
arming the device. The revised check requires a single bound virtual
Intel PCI function with the expected IDs and a single corresponding
timer identity. Two subsequent runs passed.

The negative control boot reported `R8Q_TIMER_DEVICE_MISMATCH` without
arming a timer. In the positive test QMP observed `WATCHDOG` with action
`reset`, `RESET` with reason `guest-reset` and `SHUTDOWN` with reason
`guest-shutdown`. The second boot saw reset cause 32 and recovered the
last heartbeat from console ramoops without a kernel panic. The final
marker was `R8Q_TIMER_RESET_OK`. The separate panic test passed again.
This evidence covers QEMU virt only.

### Early memory layout on QEMU virt

The [paused VM check](build.md#verify-the-early-arm64-memory-layout)
found the same virtual addresses for both builds. The loader occupied
40 bytes at `0x40000000`. The raw kernel started at `0x40200000`, the
1,315,727-byte initramfs at `0x48000000` and the 1 MiB virtual DTB
buffer at `0x48200000`. Neither effective kernel range overlapped the
other entries. A synthetic initramfs placed just after the file but
inside the effective kernel range failed the check as expected.

| Kernel | File bytes | Effective bytes in Image header | Additional bytes in RAM |
| --- | ---: | ---: | ---: |
| Base | 30,638,592 | 31,326,208 | 687,616 |
| Board experiment | 30,777,856 | 31,522,816 | 744,960 |

These placements apply only to QEMU's direct loader. They give no
evidence about the physical address map on the Samsung device.

### Board driver experiment

With the same headless DTB, the [driver audit](build.md#experimental-board-driver-build)
excluded 40 inactive subtrees. It found exact built-in aliases on 53 of 131
active nodes with compatible strings in the reference kernel. The nine
gaps in the selected checks were three SMP2P links, IPCC, AOSS, the PMIC
RTC, EPSS L3 and two bandwidth monitors. The experimental build matched
62 of 131 and passed all 25 driver checks. This ratio measures metadata
matches only. It is unsuitable as an estimate of hardware support.

The 30,777,856-byte board Image had SHA-256
`779c44d8ca41fc992ae53bf89728cf2b3d9749e31274ba5930f325e24e27a444`.
The original eight reference hashes remained intact. `make board-early`
produced `R8Q_BOARD=qemu`, `R8Q_PSTORE_MOUNTED`, a successful 4 MiB
memory check and `R8Q_EARLY_OK`. No Qualcomm peripheral was exercised.

An anonymous public checkout at `4f82c0f` repeated the incremental board
build from the third reference tree with a separately extracted source
archive. The config, Image, built-in metadata, upstream DTB and headless
DTB digests agreed. The QEMU boot and eight base comparisons passed again.

### Power state comparison

`make board-idle` checked eight CPU links in the headless DTB and membership
in two groups in each of four downstream trees. CPU entry, exit and minimum
residency figures matched. Cluster entry differed by one microsecond.
The two descriptions of the watchdog used different interrupts.
The [negative tests](../tests/idle-negative.sh) changed a CPU-to-state
link, a cluster mode and one interrupt flag in scratch copies. All three
changes were rejected. A second run also verified the PSCI and watchdog
configuration of the experimental board kernel. The
[policy review](research/kernel.md#cpu-idle-and-hardware-watchdog-comparison)
covers the differences between the Android post-boot service and Linux.
No physical power state transition or watchdog was tested.

### Charging sensor comparison

`make board-sensors` confirmed the [missing PM8150L inputs](research/lineage-dt.md#trace-charging-temperature-inputs)
in the headless tree. All four compiled downstream candidates agreed
on the provider, four consumer names, three ADC channels and two thermal
monitor links. Five conversion tables each had 23 ordered pairs. The
tables matched across the four trees. Within each tree battery and
wireless charging had identical tables and shared a channel number.

The [negative test](../tests/charge-sensors-negative.sh) rejected ten
changes in disposable copies. These included enabling the charger bus,
adding an SPMI device, collapsing four channel names into one string,
swapping inputs, pointing a zone at the ADC instead of the monitor,
changing an inherited channel, disabling the PMIC, altering a boolean
property, truncating a table and changing one value while preserving
order. The single-string case originally passed because `fdtget -ts`
joins strings with spaces. The checker now compares exact bytes for
string properties, including NUL separators. No driver was enabled and
no physical charging test was attempted.

### Linux binding validation

With [dt-schema 2026.12](build.md#validate-device-trees-against-the-kernels-schemas),
the original and headless DTBs each had two errors in the unchanged,
disabled SM8250 Venus video codec. Linux 6.18.70's binding allowed
three power domains. The DTS described four. In a separate copy of
the full schema set, changing just the Venus binding to the
[upstream correction](https://github.com/torvalds/linux/commit/ab128251dace7f234f69a51bbe3d0b40ed9814c6)
reduced both counts to zero. The kernel objects, DTBs and downloaded
sources were left unchanged.

The first negative control caught a mistake in the checker. The
validator reports the offending array index as integer 3, while the
checker expected a string. With the parser fixed, a 240-second run
reproduced the four counts. The malformed copy raised exactly one
diagnostic for the fourth domain name. The final result was
`R8Q_BOARD_SCHEMAS_ACCEPTED`. This is a comparison against two
schema sets. The two original diagnostics remain visible in the logs.

### Driver links in a diskless guest

The first [driver link probe](diagnostics.md#inspect-driver-bindings-without-a-root-disk)
incorrectly assumed one bus device per firmware node. The PL011 console
exposed three links, consistent with the serial controller and port
sharing the UART's firmware node. The revised observer preserves counts
and checks the parent paths. In the repeat, the PL031 RTC, GPIO keys
and PCI host each had one link with a driver. PL011 had three devices
and three drivers linked (`multiple 3 3`). All four QEMU expectations
passed with `R8Q_BINDINGS_ACCEPTED`. The eight reference artifact hashes
still matched. A separate 25-node list was generated for r8q. No handset
driver ran in this test.

## UFS regulator checks and virtual discovery

The [UFS comparison](research/ufs.md) passed on the headless DTB
and the four downstream candidates. Three tests then changed a PHY
link, substituted a different regulator with the same voltage and
replaced the downstream VCC consumer range with the regulator range.
All three changes were detected. These are static checks.

With `CONFIG_SCSI_UFSHCD_PCI=y` in the separate UFS lab kernel
(Image SHA-256 prefix `60d3ae24135cfed4`), the no-controller boot
reported `R8Q_UFS_ABSENT`. The positive run observed four units of
12, 8, 8 and 16 MiB, all with 4,096-byte logical blocks. Linux found
all seven synthetic GPT entries including nonconsecutive partition
numbers. Two assignments satisfied whole-disk sizes alone. Adding a
4,052 KiB second partition reduced that to one. A single 4 KiB change
left zero. All four files retained their original SHA-256 digests.
The controller reported `R8Q_UFS_GEOMETRY_OK` and `R8Q_UFS_UNCHANGED`.
Comparing that fixture against the actual stock report detected
**zero** assignments across the four units and 24 selected partitions.

QEMU 10.0.13 failed the UniPro RX and TX lane queries and rejected
the UFS timestamp operation. The lab reports
`R8Q_UFS_POWER_MODE_UNAVAILABLE` and `R8Q_UFS_TIMESTAMP_REFUSED`.
A successful partition scan cannot validate either operation or
predict behavior on the physical controller.

## Debian 13 server under QEMU virt

The offline bootstrap reported `R8Q_BOOTSTRAP_OK` after about 1,147 guest
seconds. The installed package manifest matched **196** pinned packages,
including systemd 257.13, glibc 2.41 and OpenSSH 10.0p1. A separate offline
audit verified the locked root entry, empty machine ID and absence of host
keys. The root disk used a journal and closed cleanly. A virtual installation
on a disposable copy then reported `R8Q_SEED_OK`.

The first successful `make vm` took 436 seconds on the reference host and
ended in `R8Q_VM_ACCEPTED`. Times below measure the test harness waiting for
a shell returning the expected boot ID. TCG, competing host work, SSH retries
and the reboot request affect these values. They do not predict handset speed.

| Phase | SSH ready | Durable job count observed | Additional checks |
| --- | ---: | ---: | --- |
| First systemd boot | 68.6 s | 1 | Host key pinned from disk. Untrusted user key and root denied. |
| Warm restart in the same VM | 74.1 s | 3 | Different boot ID and previous journal, Git data and job state present |
| Cold launch in a new VM process | 57.4 s | 4 | Different boot ID and previous journal, Git data and job state present |

Each boot exercised one deliberately failed canary, one automatic restart,
cgroup quotas, a recent health timer sample and a 4 MiB RAM check. Tailscale
created its TUN interface and remained at `NeedsLogin`. The operator used
tmux across separate SSH connections, created a Git commit, created a
Python venv and imported SQLite, and ran Node on arm64. Git 2.47.3, gh 2.46.0,
Python 3.13.5, Node 22.23.3, npm 10.9.9 and Tailscale 1.104.5 reported versions.
The profile disk, root copy and final shutdown checks completed successfully.

### Failures that changed the implementation

- A preliminary offline installation with a Debian cloud kernel timed out
  while the ARM64 shell walked a large package index under emulation.
  A filtered, hash-checked subset of the signed index now serves the
  temporary offline bootstrap. The full index remains in the base.
- The first installed system held unlinked inodes open across package
  upgrades. A static PID 1 avoids holding the old loader, libc and shell.
  The next trial found a BusyBox applet shadowing Debian dpkg. Explicit paths
  now select the distribution tools. A read-only remount, clean journal
  check and all five e2fsck passes are required before promoting the disk.
- QEMU assigned the read-only profile disk to `vda` with the original
  MMIO ordering. The kernel could not find the requested init and panicked
  on a disposable VM. Fixed PCI slots for the root and profile disks
  resolved the issue. The successful sequence above used those slots.

## One hour of supervised Codex tasks under ARM64 emulation

The `make vm-clients MINUTES=60` run using the job later committed in
[8e4514f](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/8e4514f)
completed in 4,550 seconds including staging, three boots and shutdown.
The pinned CLI actually executed a shell tool in its read-only profile with
an ephemeral home. A deterministic local provider accepted the randomly
generated file contents. The operator's independent CLI check also passed.
This first version checked the read operation. It did not attempt a write.

| Observation | Result |
| --- | --- |
| SSH ready at first boot, warm reboot, cold launch | 82.6, 73.5, 77.9 s |
| Supervised task count on those boots | 1, 2, 3 |
| Canary checkpoints on those boots | 2, 10, 13 |
| Cold window | 61 observations, 60 intervals in 3,618.8 s |
| New supervised tasks in this window | 13, final count 16 |
| New canary checkpoints in this window | 120, final count 133 |
| Guest MemAvailable during the window | 1,311,748–1,363,452 KiB |

The job retained its counter across both restarts. No unexpected supervised
agent restart occurred. The separate canary recovered once per boot. The
last disk check completed all five passes and the run ended in
`R8Q_VM_ACCEPTED`. See [how to produce a summary](lab.md#summarize-one-complete-observation).

The first run used the original TCG cache setting. The host container memory
limit was raised from 2,400 to 2,800 MiB during this run. Guest RAM stayed at
1,536 MiB. Later runs use the bounded TCG cache. The virtual console recorded
timer latency and `VFS: Mount too revealing` warnings. The CLI completed the
file reads. This result alone cannot establish sandbox isolation, real model
availability, phone power use or long-term reliability.

### Second hour with resource accounting and a write-denial check

The next experiment used the bounded TCG cache and a separate Debian
installation. An initial attempt using a temporary home under the job's
state directory saw a supervised agent restart. The operator's CLI still
worked. Moving the ephemeral home back to the service's private temporary
directory restored the expected behavior. The precise cause remains open.

The repeat ran for 4,778 seconds including provisioning. The operator and
supervised client both used real shell tools. The read-only test rejected
an attempted workspace write, then read a fresh challenge. The local
[client checks](lab.md#other-local-client-checks) passed for GitHub CLI
preferences, Vercel telemetry preferences, Supabase initialization and
migration creation, and an AI Memory write, read and search over loopback.
This run predates the stricter check for zero migration bytes. That check
was exercised separately. These tests used no production API.

| Observation | Result |
| --- | --- |
| SSH ready on first, warm and cold starts | 134.3, 85.4 and 70.6 s |
| Supervised completions on those boots | 1, 3 and 4 |
| Canary checkpoints on those boots | 2, 17 and 19 |
| Cold window | 61 observations in 3,609.8 s |
| Window progress | 12 agent tasks and 120 canary checkpoints, ending at 16 and 139 |
| Guest MemAvailable in the window | 1,309,192–1,359,616 KiB |
| Cold-boot job cgroup peaks | 441,328 KiB and 33 tasks |
| Window CPU usage and throttling | 488.478466 s used, 12.701379 s throttled |
| Job memory high and max counter increments | Both zero |

All five filesystem check passes completed, followed by `R8Q_VM_ACCEPTED`.
The host container hit its 2,400 MiB memory limit during the run. Its
`memory.events` showed 456 max events and zero OOM or OOM kills. These
are separate from the job cgroup in the guest. The first launch logged
a failed health service start. Later timer samples succeeded. The cause
of the initial failure was not established. The console also reported
the mount warning from the previous experiment. The new denial check
covers one path and one operation. It cannot certify the sandbox.

### Board kernel and checkpoint regression

A separate anonymous checkout of [84be92d](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/84be92d)
reused the local build cache, checked all eight reproduction entries
and ran `make vm-board-clients MINUTES=65` with the hardened job
counter. All three launches reported `6.18.70-r8q-board-lab`. SSH
was ready after 79.1, 79.7 and 74.3 seconds respectively. The first
observations across boots showed 1, 3 and 4 supervised completions
and 3, 18 and 20 canary checkpoints. The local client checks and
the write-denial check passed.

The measured cold window lasted 3,906.0 s. Results from
`tools/soak_report.py --require-board --hourly` follow. The first
observation is the baseline. The two periods exclude it.

| Nominal minutes | New Codex tasks | New canary checkpoints | New timer records | Minimum available KiB | Task median, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1–60 | 13 | 120 | 57 | 1,316,860 | 24,725 |
| 61–65 | 1 | 10 | 5 | 1,349,780 | 23,915 |

The final counts were 18 and 150. The agent's memory peak was 435,252 KiB
with zero new memory-high or memory-max events. The longest gap between
health records was 69 s and the oldest observed sample was 63 s old.
All 66 memory checks passed. The guest closed its journal cleanly and
the last ext4 check passed. The consoles still recorded the mount
warning described above and a delayed high-resolution timer interrupt.
A separate QEMU experiment shared this workstation during the test.
These timings include software emulation.

## Extended supervised agent runs

Two independent public checkouts completed `make verify-artifacts` and
`make vm-board-clients` with separate disposable Debian disks. The
16-hour trial used [4f82c0f](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/4f82c0f).
The 12-hour trial used [e2ee6e2](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/e2ee6e2)
with a hardened counter and cached inputs. The periods overlapped on
one x86-64 workstation. The longest continuous observation was **16 hours
on QEMU virt**. Each guest booted the same experimental Linux Image with
its own virtual hardware description.

The real ARM64 Codex CLI used a local scripted provider and shell tools
as a non-root service. The controller checked a denied workspace write,
a fresh read challenge and the [other local clients](lab.md#other-local-client-checks).
SSH authentication, service state, previous boot logs and checkpoint
progress passed on both installations. Tailscale remained unregistered.
The [network outage tests](#combined-wi-fi-and-tailscale-outage) used
separate guests.

| Measurement | [16 hours](measurements/board-16h.json) | [12 hours](measurements/board-12h.json) |
| --- | ---: | ---: |
| SSH ready on first, warm and cold boots, s | 55.0, 64.8, 54.5 | 66.2, 75.0, 71.0 |
| Elapsed after the cold baseline, s | 57,606.5 | 43,205.1 |
| Cold observations and 4 MiB RAM checks | 961 | 721 |
| Agent completions during the window | 219 | 164 |
| Completions per full nominal hour | 13–14 | 13–14 |
| Canary checkpoints during the window | 1,914 | 1,436 |
| Final agent and canary counters | 222 and 1,928 | 168 and 1,454 |
| New health records | 897 | 671 |
| Longest health gap and oldest sample, s | 70 and 65 | 69 and 67 |
| Guest MemAvailable, KiB | 1,307,188–1,362,300 | 1,306,552–1,362,076 |
| Agent peak memory, KiB | 434,692 | 436,472 |
| Peak agent cgroup task count | 42 | 39 |
| Agent CPU usage and throttling, s | 5,032.075 and 232.456 | 3,957.222 and 239.728 |
| Agent task p50 / p95 / maximum, s | 20.212 / 35.739 / 55.668 | 21.135 / 30.460 / 35.885 |
| RAM check p50 / p95 / maximum, ms | 62.248 / 124.036 / 434.895 | 61.217 / 109.328 / 280.023 |

Both [hourly series](measurements/README.md) showed progress in every
block. The controller observed at most five nominal minutes between
agent count increases. The guest checks detected no unexpected restart,
OOM or task limit hit. The agent's `memory.high` and `memory.max` event
counts stayed at zero. The outer containers independently reached their
2,800 MiB limits. Their last sampled `memory.events` counters showed 46
and 206 max events respectively, with zero OOMs and OOM kills.

The workstation's interactive session was interrupted during the tests.
Both controllers and VMs continued. A second capture of each container's
output gave the same numerical report as the original log. Both processes
exited successfully. Each final filesystem had a clean journal and passed
all five stages of `e2fsck -fn`. The SHA-256 of each original 5 GiB base
file matched its own pre-run value.

Both cold consoles recorded one delayed high-resolution timer interrupt
and repeated `VFS: Mount too revealing` messages. Linux returns
[`EPERM` at this check](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/fs/namespace.c#L3755-L3758)
in [both mount paths](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/fs/namespace.c#L4462-L4466).
The messages alone do not identify the caller or requested mount. The
specific read and denial tests passed. General containment, real provider
behavior, physical Wi-Fi, charging and sustained phone operation remain
unverified.

## Verified edit and recovery after a local commit

The first [workspace run](lab.md#recover-an-edited-git-project-before-marking-work-complete)
failed before invoking the CLI. The test required exactly one interface
in the service's private network namespace. A smaller guest with the
same unit and kernel confirmed a second interface through both sysfs
and netlink. Only `lo` was up. The fallback tunnel `sit0` was down,
with zero addresses. The worker now checks link type, flags, address
assignment and state. Negative controls reject an active or addressed
tunnel and any unexpected interface.

The complete rerun took 445 s. A dynamic user ran the official ARM64
Codex client once with a disposable checkout and a scripted local
provider. The server required a failing test with a fresh value,
then a passing result for the requested edit. The supervisor verified
the expected file contents, clean index and unchanged starting commit.
It published two local commits in a separate repository, ran Git
integrity checks and exited with status 75 before recording completion.

A new worker PID recovered the original revision after exactly one
service restart. A separate QEMU process then booted with the same disk
and pinned key. The worker confirmed the receipt, both commits and
the matching revision in the previous journal. No additional client
invocation or service restart occurred in the cold boot. Both ext4
checks passed. The controller reported `R8Q_WORKSPACE_RECOVERED`,
`R8Q_WORKSPACE_PERSISTED` and `R8Q_WORKSPACE_ACCEPTED`. The guest
console still showed the mount warning seen in the read-only tests.
This demonstrates recovery at one specific boundary. It cannot establish
general sandbox isolation, model reasoning or exactly-once delivery
to an external service.

With the same refactored client and guest launcher, the separate
read-only watchdog profile passed again in 402 s including lint and the
176 builder tests. The restoration onto a second installation passed
again in 372 s. Both retained the negative controls described below.

## Stalled agent and bounded restarts

The first [watchdog run](lab.md#recover-a-stalled-agent-and-bound-repeated-failures)
confirmed agent recovery but failed the separate retry limit check.
The check expected `Result=start-limit-hit`. A smaller diagnostic VM
ran the same exit-42 program through both a symlink and a regular file.
Each unit ended in the failed state with `Result=exit-code`,
`ExecMainStatus=42`, `NRestarts=5` and a five-start limit in five minutes.
The revised test also requires five distinct worker PIDs and a subsequent
refusal from PID 1. A result string or counter alone cannot satisfy it.

The rerun took 427 seconds including staging and disk checks with
cached clients. The dedicated 1 GiB profile omitted the unrelated
developer clients. Both offline Codex tool calls completed. The first
process stopped reporting progress after checkpoint one. The journal
recorded the watchdog timeout from PID 1. A single automatic restart
produced checkpoint two, and the new process remained healthy for
more than the 30-second watchdog period. The independent failure loop
hit the expected start limit. The canary advanced from 2 to 7 and
the longest health interval was 62 seconds. `R8Q_WATCHDOG_RECOVERED`
and `R8Q_RESTART_LIMIT` preceded a clean shutdown, ext4 check and
`R8Q_WATCHDOG_ACCEPTED`. This simulates a stall after successful
persistence. External operations still need idempotency and replay tests.

A further run exercised the hardened checkpoint writer on both the
normal disk and a 1 MiB private tmpfs. The guest confirmed `ENOSPC`
on a second write to a separate counter, re-read the original value,
checked for partial files and committed the update after freeing the
allocation. The service kept its own two verified completions. In
addition to the recovery and restart-limit markers the controller saw
`R8Q_SPACE_RECOVERED`. The canary advanced from 2 to 6, the maximum
observed health gap was 62 seconds and the final ext4 check passed.
The quota test cannot predict how a full root volume would affect
the journal or other services.

## Restore test with two independent installations

The [application recovery drill](lab.md#recovery-onto-a-second-installation)
completed in 537 seconds with `R8Q_RESTORE_ACCEPTED`. An 11,384-byte SSH
transfer carried a generated Git bundle and a SQLite online backup taken
with a nonempty WAL. The controller confirmed that the first disk copy was
gone before provisioning the replacement. Both boots used pinned host keys.
The second host key differed and the first operator key was rejected.

The replacement refused a truncated transfer before creating the output
directory. The intact transfer passed Git and SQLite integrity checks and
the revision and challenge matched. The sum of squares resumed from step
10,000 and reached `2666866670000` at 20,000. Another SSH connection
confirmed the result. Both filesystem checks after shutdown passed.
Separate local tests also rejected a mixed database and repository,
unexpected fields and an existing destination. The backup was a disposable
lab fixture. No personal projects or credentials were transferred.

## Offline Node bindings and Python API

Both [development package tests](lab.md#test-native-development-packages-offline)
used independent copies of the same Debian ARM64 base and the experimental
board kernel on QEMU virt. Neither VM mounted a workstation project.
Each test required an advancing canary, continued health samples, an
orderly shutdown and a clean ext4 check.

* `make vm-native` verified 15 pinned npm archives in two batches. Both
  offline reinstalls passed with lifecycle scripts disabled. The guest
  exercised the ARM64 bindings with synthetic source, CSS, layout and
  database inputs. The two batches took 356.5 s from the SSH client.
  Canary checkpoints advanced from 1 to 13. The last observation had
  seven timer samples and a longest gap of 66 s.
* `make vm-python` verified 27 wheels including eight AArch64 builds.
  The new virtual environment passed `pip check`. The API rejected two
  invalid requests with HTTP 422, accepted a multipart upload and returned
  `333383335000` after a server restart using its SQLite file. The SSH
  operation took 198.1 s. Checkpoints advanced from 1 to 8. Five timer
  samples had a longest gap of 66 s.

An initial npm trial on the x86-64 host rejected a platform package.
Installing inside the target architecture resolved the mismatch. In a
first VM run the guest checks passed but a concurrent edit to the running
host launcher caused a shell parse failure. The results above are from a
complete rerun with an unchanged launcher. Keep build scripts immutable
during use. Elapsed times include software emulation. These checks do
not cover whole applications, actual databases on the network, customer
data, deploys or throughput on the Galaxy.

## Recovery from an abrupt VM stop

Two attempts at the [interruption test](lab.md#abrupt-guest-stop-during-a-database-update)
reached the new boot but returned no usable transaction evidence. The
second captured an empty response. The controller had just transferred
a helper over SSH without synchronizing the file or directories. The
revised test explicitly synchronizes the helper and creates an identical
control without requesting a flush. The control never runs.

In a 377-second test using the board kernel on virt, the two copies had
the same SHA-256 before the interruption. The writer held a transaction
open with a 271,952-byte WAL. The controller confirmed the reader saw
one committed row and a competing write was blocked. It stopped only
the QEMU child. The ext4 header then required recovery.

After a fresh launch, the synchronized program retained its hash while
the 3,936-byte control file was empty. This reproduced a mechanism for
the earlier failure. The WAL length and committed value survived, the
uncommitted update and inserts were absent, and a new write, checkpoint,
reopen and integrity check succeeded. The canary advanced from 1 to 4.
Journald renamed both the system and user journal files after the
unclean stop. The previous boot's job result was still readable.
The final read-only ext4 check passed with `R8Q_INTERRUPTION_ACCEPTED`.
This test leaves physical storage and battery behavior open.

## Emulated USB recovery link

The [diskless serial experiment](diagnostics.md#usb-serial-diagnostics-without-a-root-disk)
transferred two complete 4 MiB test results over ACM at guest uptimes 5
and 10 seconds. The initial run logged a dummy host controller timer with
no pending requests during teardown. With a one-second pause between
closing the ports and detaching, the repeat delivered both reports at
5 and 11 seconds without that message. It ended with
`R8Q_EARLY_USB_ACCEPTED`. Both ends were emulated.

The dedicated `6.18.70-r8q-usb-lab` build booted on the same ARM64 virtual
machine. The internal dummy host controller bound both functions. A serial
marker traversed ACM. NCM delivered three of three ICMP replies in each
direction across separate network namespaces. The isolated peer verified
the SSH host key and ran the 4 MiB health check as `operator`. The gadget
detached and ext4 passed the final checks. The original one-stage `make vm-usb`
reported `R8Q_USB_ACCEPTED` in 81 seconds including staging.

The expanded `make vm-usb` took 313 seconds under concurrent load with one
host CPU allocated. After the initial test, a second VM boot successfully
matched `20-r8q-usb.network` and acquired the configured address. The
observer received all three replies and an authenticated SSH command
completed. Removing the simulated cable removed the observer's interface
and route. All three replies and a second pinned SSH command succeeded on
reattachment. Neither daemon restarted. The run reported
`R8Q_USB_NETWORKD_OK`, passed all five filesystem checks and ended with
`R8Q_USB_ACCEPTED`.

All USB endpoints in this experiment were internal. The Galaxy was not
attached to the VM. The real handset tests used stock Android and Samsung
Download Mode. See the [transport test](lab.md#virtual-usb-recovery-channel).

## Tailscale on an isolated virtual network

In a separate, offline ARM64 transport test, two Tailscale 1.104.5 daemons
connected to the private test control server. Both reported Running and saw
one peer. The observer routed the peer address over `tailscale0`. Three of
three overlay pings returned and OpenSSH completed the non-root memory test.
The server daemon then stopped and restarted with the same state. The test
observed three replies for four packets during reconnection. A second SSH
session succeeded without another Tailscale login. This was recovery after
an interruption. Continuous packet delivery was not demonstrated.

`make vm-tailnet` ended in `R8Q_TAILNET_ACCEPTED` after 145 seconds including
the cached Go build, profile staging, the two sessions and a clean ext4
check. See [the test topology](lab.md#local-tailscale-transport-test). No
production control plane, access policy or real handset was involved.

## Virtual Wi-Fi recovery

The isolated [Wi-Fi test](lab.md#autonomous-wi-fi-on-emulated-radios)
ran with Linux `6.18.70-r8q-wifi-lab`. WPA2-PSK with CCMP, a DHCP lease,
three of three ICMP replies and a signed-in non-root SSH memory check worked
at first association, after an access point outage and after a cold launch.
The first boot observed disconnection and loss of reachability before the
same supplicant rejoined. The cold boot found the previous journal marker.
All disk checks passed. `make vm-wifi` took 607 seconds including staging
at a CPU limit of 0.85 under concurrent host load. It reported
`R8Q_WIFI_ACCEPTED`.

The cold shutdown logged refused udev worker messages for the emulated
ARM performance monitor after the final success marker. QEMU powered down
and the ext4 journal was clean. The built-in driver still attempts to
request `regulatory.db` before mounting the root disk.

A subsequent 493-second run added Debian's upstream-signed database
(`wireless-regdb` 2026.09.03-1~deb13u1). The three Debian Release
signatures verified, as did the ARM64 index and package hashes. After
mounting the disk the kernel accepted the database on both launches,
rejected a truncated signature with error -61 and accepted the intact
signature again. Both boots then passed association, DHCP, pinned SSH
and disk checks. No physical RF or regulatory operation is implied.

### Restoring time over simulated Wi-Fi

The first [clock test](lab.md#recover-time-after-a-cold-start) passed in
298 seconds. Using a fixed 2030 date produced filesystem time warnings.
The temporary configuration file was also too restrictive for systemd.
The revised test uses times in the recent past, readable time settings
without secrets and orderly shutdown of the local SNTP responder.

A 346-second repeat passed with no recurrence of those warnings. The
guest detected an RTC four hours behind the simulated reference, then
synchronized over Wi-Fi. After a complete guest shutdown, it recovered
the saved lower bound before association. It then synchronized to a
second simulated reference 30 minutes ahead of the first. Both launches
passed the regulatory database and SSH checks. The VM reported
`R8Q_CLOCK_BEHIND`, `R8Q_CLOCK_SYNCED`, `R8Q_CLOCK_FLOOR` and a second
`R8Q_CLOCK_SYNCED` in order, followed by `R8Q_WIFI_CLOCK_ACCEPTED`.
No physical RTC, real time source or production TLS connection was tested.

### Combined Wi-Fi and Tailscale outage

The first [combined run](lab.md#ssh-through-tailscale-across-a-wi-fi-outage)
reached sshd through the tunnel, which refused the valid observer key.
A private umask also restricted the **public** key to root. A reproducer
confirmed 0600 for both key files with umask 077. The helper now sets
the temporary public file to 0644 and requires 0600 for the private one.

The repeat used the independently installed Debian disk and the pinned
builder. It took 542 seconds from profile staging to the final ext4 check.
The operator passed the RAM check over direct SSH and over Tailscale before
and after the outage. During loss of both routes the non-root canary
advanced. The station reassociated with the same process, the server daemon
kept its PID and both Tailscale node IDs persisted without another login.
The result was `R8Q_WIFI_TAILNET_ACCEPTED`. The wireless link, controller,
relay, clients and addresses were entirely local to the VM.

A further 339-second run added a tmux pane to the combined test.
`R8Q_TMUX_WAITING` preceded loss of both routes. A new SSH connection
through the recovered tunnel delivered input to the original process.
The PID check passed with `R8Q_TMUX_RESUMED`, then the machine shut
down and the disk check passed. No reconnect logic ran inside the pane.

With the signed regulatory data added, the combined outage test passed
again in 280 seconds. The negative and positive database checks preceded
the SSH, Tailscale, canary and tmux evidence.

## Network and application recovery repeats

Four additional runs from a common checkout used disposable disks.
Each ran alongside an independent, longer agent test. Times include
profile preparation and the final filesystem checks. Cached inputs
and concurrent work affect these measurements.

| Command | Elapsed | Controller evidence |
| --- | ---: | --- |
| `make vm-usb` | 254 s | Both gadget functions, SSH, automatic address assignment and SSH after a link outage |
| `make vm-tailnet` | 182 s | Encrypted tunnel, SSH and reconnection with the restarted peer |
| `make vm-wifi-tailnet` | 338 s | Regulatory data checks, both routes down, job progress, reassociation, SSH via the restored tunnel and the original tmux process |
| `make vm-restore` | 412 s | 11,384-byte backup, deletion of the source disk copy, fresh identity, truncated backup rejected and recovery verified |

## What is still unproven

The upstream kernel still needs physical UFS, boot and reset testing.
The downstream handset tests leave long-term charging, battery depletion,
charger-only cold startup, extended unattended uptime and a complete
stock restoration unproven. Treat the
[stock recovery requirements](recovery.md) as open. The [original release checks](physical.md)
found conditions that block automatic restore.
