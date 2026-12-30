# Galaxy S20 FE Linux ARM64

A native Linux development server for the **Samsung Galaxy S20 FE SM-G780G/DS**
(LTE, Snapdragon 865, SM8250, `r8qxx`). One handset runs a small Debian
system with OpenSSH, Tailscale, resource-limited tmux sessions and ARM64
command-line clients. Use the [project hub](docs/console.md) from SSH
or tap the phone's screen, unlock it and open a terminal. The server
keeps running with the display off.

**[Debian 13 runs natively over Wi-Fi](docs/physical-boot.md#unattended-server).**
The phone uses its original CVJ1 bootloader and DTBs, Linux 4.19.325
with Samsung board drivers and systemd on internal UFS. SSH worked
on battery with USB unplugged. The handset ran a live Codex task
and [published its own tested change](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/994c267981eae1ac2f14006f5f61f047fcfaa4c7).
The separate 6.18.70 builds target the lab. **Do not flash the lab artifacts.**
There is no universal installer. A shared `r8q` codename does not establish
model compatibility. Read the [recovery limitations](docs/recovery.md).

[Português](docs/pt-BR.md#uso-do-servidor) · [Touch and SSH](docs/console.md) · [Architecture](docs/architecture.md) · [Validation](docs/validation.md) ·
[Recovery](docs/recovery.md) · [Contributing](CONTRIBUTING.md)

## What works today

| Environment | Evidence |
| --- | --- |
| Physical SM-G780G/DS, stock Android | [Hardware inventory](docs/hardware.md), a one-hour observation, Wi-Fi checks, a temporary Node → Python/SQLite → Git workload and [two returns to Android](docs/validation.md#physical-mode-rehearsal-and-two-returns-to-android) after entering Recovery and Download Mode. |
| Linux x86-64 workstation | [Cross-build](docs/build.md) of Linux 6.18.70, two DTBs, a static health utility and a diagnostic initramfs. [Downstream comparison](docs/research/lineage-dt.md) of reserved RAM, WLAN, power and thermal wiring. |
| ARM64 QEMU virt | [Diskless boot and crash capture](docs/diagnostics.md) using the project kernel. [Debian lab](docs/lab.md) with SSH, supervised offline Codex, checkpoints, warm and cold starts. Separate tests exercise USB serial, SSH over USB, simulated Wi-Fi loss and two Tailscale peers using a local test controller. |
| Native SM-G780G/DS | [USB rescue and Debian](docs/physical-boot.md), a 223 GiB ext4 root, [Wi-Fi recovery](docs/native-debian.md#radio-bring-up), key-only OpenSSH over LAN and Tailscale, reboot without buttons, [temperature and charge monitoring](docs/native-debian.md#power-and-temperature), GitHub and Codex. |
| On-device terminal | [1080 × 2400 DSI display, touchscreen and PIN lock](docs/console.md), a software keyboard and a shared menu for local Git checkouts. A second phone connected directly through Termius over Tailscale. |

The longest [ARM64 VM trial](docs/validation.md#extended-supervised-agent-runs)
completed 219 supervised Codex tasks in 16 hours with a scripted local
provider. A separate 12-hour run completed 164. See the [hourly
measurements](docs/measurements/README.md) and [limitations](docs/validation.md#what-is-still-unproven).
No binary images, user credentials or Samsung firmware are distributed here.

## Physical development path

The [firmware and UFS observations](docs/physical.md) determine the
[CVJ1 kernel and RAM rescue build](docs/native-build.md). Use the
[ACM console](docs/native-usb.md) for diagnosis. The [native Debian
profile](docs/native-debian.md) stages services and ARM64 clients on
a separate copy of the base. None of these build steps writes a handset.
See [operating the server](docs/server.md) for key enrollment, checks
after reboot and the tested development workflow. The unlocked phone
uses an unencrypted root filesystem and an older board kernel. Keep
physical control of it and limit the privileges of accounts on the device.

## Reproduce the lab

Use an ordinary Linux account with a working Docker Engine, Python 3.11+,
GNU Make, a C compiler, liblz4.so.1, Git, Bash, curl, xz, GnuPG, gpgv and
dirmngr. Read the [build notes](docs/build.md)
and allow about 15 GiB free for the core lab. Budget 25 GiB for all optional
targets, including the build caches and extra virtual disks. These are
estimates. The following commands require no phone.

```sh
git clone https://github.com/profwilll/galaxy-s20-fe-linux-arm64.git
cd galaxy-s20-fe-linux-arm64
make test
make builder
make test-builder lint
make verify-kernel
make kernel
make early
make pstore
```

`make pstore` exercises one deliberate panic in an isolated, diskless VM.
It uses its own test init. Use [the virtual installation guide](docs/lab.md)
for Debian, service checks, agent tests and longer observations. The
[hub migration notes](docs/hub.md) describe what can move to ARM64.

| Optional test after the steps above | Commands in the same checkout |
| --- | --- |
| Compare boot artifacts with the published hashes | `make rootfs verify-artifacts` |
| Inspect the downstream memory reservations | `make reference-dt memory-map` |
| Verify persistence and offline command-line clients for an hour | `make rootfs vm-clients MINUTES=60` (requires Node 22 and npm 10) |
| Diskless USB diagnostics and SSH over a second emulated USB link | `make usb-kernel early-usb rootfs vm-usb` |
| Scan synthetic UFS logical units without mounting them | `make ufs-kernel vm-ufs` |
| Check UFS, idle states and the [missing charging sensor paths](docs/research/lineage-dt.md#trace-charging-temperature-inputs) against four downstream candidates | `make board-kernel downstream-history board-ufs board-idle board-sensors` |
| Test a virtual hardware watchdog and retained crash logs | `make timer-kernel vm-timer-reset` |
| [Recover a verified Codex edit](docs/lab.md#recover-an-edited-git-project-before-marking-work-complete) after a controlled service failure | `make rootfs board-kernel vm-workspace` (requires Node 22 and npm 10) |
| Check server recovery after a stalled agent or a full test volume | `make rootfs board-kernel vm-watchdog` (requires Node 22 and npm 10) |
| Run native npm bindings and a Python API offline in the guest | `make rootfs board-kernel vm-native vm-python` |
| Interrupt an active SQLite transaction in a disposable VM | `make rootfs board-kernel vm-interrupt` |
| Restore a synthetic Git project and SQLite job on a clean guest | `make rootfs vm-restore` |
| Restart a Tailscale peer | `make rootfs vm-tailnet` |
| Exercise SSH during Wi-Fi loss, reconnect and restore time | `make rootfs wifi-kernel vm-wifi vm-wifi-tailnet vm-wifi-clock` |

Run `make rootfs` once for a given package snapshot. Omit that target
when reusing a completed base disk. The optional kernel targets can also
reuse a completed build. Run lab targets sequentially. All emulated network
identities are disposable. See the [UFS checks](docs/research/ufs.md) for
the differences between virtual logical units and the phone's controller.

## Collect evidence on a matching stock phone

Only the probe below is read-only on the phone. Connect one authorized
device with current Android SDK Platform Tools. Use a trusted checkout.

```sh
umask 077
mkdir -p .local/device
python3 tools/phone.py probe >.local/device/before.json
```

Review the report privately. The [optional tests](docs/build.md) are separate
commands. Some temporarily transfer executables and write disposable files
under `/data/local/tmp`. None changes the bootloader or installs an Android app.
See [recovery and physical mode checks](docs/recovery.md) before planning a
hardware boot. Never post full reports or console logs in issues.

## Project map

| Directory | Purpose |
| --- | --- |
| [kernel](kernel) | Pinned sources, configuration fragment, board derivative and diagnostic init |
| [src](src) | Portable telemetry, bounded memory test and [optional local console](src/console) |
| [config](config) | Candidate OpenSSH, networkd and systemd configuration |
| [buildenv](buildenv) and [tools](tools) | Cross compiler, probes, image preparation and artifact inspection |
| [lab](lab) and [tests](tests) | Virtual-only fixtures, package locks and behavioral tests |
| [docs](docs) | [Upstream research](docs/research/kernel.md), decisions, installation, recovery and validation |

New project code uses the [MIT license](LICENSE) unless stated otherwise.
The board DTS derivative uses [GPL-2.0-only](LICENSES/GPL-2.0-only.txt).
See the [upstream and licensing record](UPSTREAM.md) for third-party inputs.
Generated data lives under `.local/` and must stay outside Git.
