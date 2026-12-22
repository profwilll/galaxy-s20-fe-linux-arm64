# Galaxy S20 FE Linux ARM64

A headless Linux bring-up project for the **Samsung Galaxy S20 FE SM-G780G/DS**
(LTE, Snapdragon 865, SM8250, `r8qxx`). The intended service is a small
Debian development host with OpenSSH, Tailscale, bounded background jobs
and command-line AI clients.

**No validated phone installer exists. Do not flash the build artifacts.**
The kernel runs on QEMU virt. The physical handset still runs its locked
Samsung OS. A shared `r8q` codename does not establish model compatibility.

[Português](docs/pt-BR.md) · [Architecture](docs/architecture.md) · [Validation](docs/validation.md) ·
[Recovery](docs/recovery.md) · [Contributing](CONTRIBUTING.md)

## What works today

| Environment | Evidence |
| --- | --- |
| Physical SM-G780G/DS, stock Android | [Hardware inventory](docs/hardware.md), a one-hour observation, a local Wi-Fi check and a temporary ARM64 Node → Python/SQLite → Git workload. Selected development clients reported their versions. |
| Linux x86-64 workstation | [Cross-build](docs/build.md) of Linux 6.18.70, two DTBs, a static health utility and a deterministic diagnostic initramfs. No host service installation. |
| ARM64 QEMU virt | [Diskless boot and crash capture](docs/diagnostics.md) using the project kernel. [Debian lab](docs/lab.md) with SSH, jobs, TUN, warm and cold starts and a separate virtual USB serial and network test. |
| Native SM-G780G/DS | Experimental board description. Boot chain, power, thermal control, Wi-Fi, real UFS, physical USB gadget and long-term stability are open. |

Check [measured results and limitations](docs/validation.md) before interpreting
a successful command. No binary images, user credentials or Samsung firmware
are distributed here.

## Reproduce the lab

Use an ordinary Linux account with a working Docker Engine, Python 3.11+,
GNU Make, a C compiler, Git, Bash, curl, xz, GnuPG, gpgv and dirmngr. Read the [build notes](docs/build.md)
and allow about 15 GiB free. The following commands require no phone.

```sh
git clone https://github.com/profwilll/galaxy-s20-fe-linux-arm64.git
cd galaxy-s20-fe-linux-arm64
make test
make builder
make lint
make verify-kernel
make kernel
make early
make pstore
```

`make pstore` exercises one deliberate panic in an isolated, diskless VM.
It uses its own test init. Use [the virtual installation guide](docs/lab.md)
for Debian, service checks, agent tests and longer observations. The
[hub migration notes](docs/hub.md) describe what can move to ARM64.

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
| [src](src) | Portable single-sample telemetry and bounded memory test |
| [config](config) | Candidate OpenSSH, networkd and systemd configuration |
| [buildenv](buildenv) and [tools](tools) | Cross compiler, probes, image preparation and artifact inspection |
| [lab](lab) and [tests](tests) | Virtual-only fixtures, package locks and behavioral tests |
| [docs](docs) | [Upstream research](docs/research/kernel.md), decisions, installation, recovery and validation |

New project code uses the [MIT license](LICENSE) unless stated otherwise.
The board DTS derivative uses [GPL-2.0-only](LICENSES/GPL-2.0-only.txt).
See the [upstream and licensing record](UPSTREAM.md) for third-party inputs. Generated data lives under
`.local/` and must stay outside Git.
