# Validation record

Measurements from 2026-12-22. The [handset](hardware.md), the emulated
ARM64 machine and the x86-64 build host are three separate test environments.
The tests have no production credentials. Raw logs and identifiers stay local.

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

## What is still unproven

There has been no native phone boot, hardware charger or thermal-control
validation, UFS write test under mainline, persistent native Wi-Fi, physical
reset test, tailnet enrollment or unattended phone workload. Treat the
[stock recovery requirements](recovery.md) as open. The stock firmware
inspector has only been tested against synthetic archives.
