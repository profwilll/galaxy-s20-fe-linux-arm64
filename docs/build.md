# Build the ARM64 lab

The reference host is x86-64 Linux. Use Bash, GNU Make, Git, Python 3.11+,
curl, xz, tar, gzip, a C compiler and Docker Engine. ADB is optional.
Run the commands as an ordinary user with an existing, authorized Docker
installation. Do not add users to a privileged group just to run a build.
Budget several GiB of free space and allow time for cross-compilation.

```sh
make test
make builder
make lint
make health
make dtb
make kernel
```

The builder is Debian 13 pinned by image digest. Its compiler and QEMU packages
come from Debian's signed repositories and may receive updates. The exact
resolved versions are saved with each full build. The regular build container
runs as the caller without networking, extra capabilities, a Docker socket or
ADB. Its source mounts are read-only. The Debian foreign bootstrap runs in a
separate networked disposable container with no host mounts. No privileged
container or host binfmt registration is needed.

`JOBS=2`, `LAB_CPUS=2` and `LAB_MEMORY=2400m` are the defaults for the offline
builder. Lower the CPU limits if the workstation is busy. Avoid concurrent
kernel targets that share the output directory.

## Inputs and outputs

- [Linux 6.18.70](https://cdn.kernel.org/pub/linux/kernel/v6.x/) is pinned in
  [kernel/SHA256SUMS](../kernel/SHA256SUMS). The fetcher checks the archive
  on every invocation and reuses an existing extracted tree. For a pristine
  reproduction use a fresh clone. Review new release signatures against
  [kernel.org guidance](https://www.kernel.org/signature.html) before changing
  a pin. Hash matching alone does not authenticate a maintainer.
- [The build script](../tools/kernel) filters the arm64 defconfig for Qualcomm,
  excludes optional module entries and applies the
  [headless fragment](../kernel/headless.config). Kconfig resolves the result.
  [The checks](../tests/kernel.sh) require early storage, USB, pstore, network,
  systemd and QEMU guest features. Inspect `.local/work/kernel/.config` before
  changing the hardware path.
- `.local/work/kernel/arch/arm64/boot/Image` is a raw kernel with EFI stub.
  `dts/qcom/sm8250-samsung-r8q.dtb` in that directory is a separate upstream
  device tree. See `.local/work/kernel/SHA256SUMS` and `builder.packages`.
  Verify with `(cd .local/work/kernel && sha256sum -c SHA256SUMS)`.
- No Android boot header, AVB metadata, custom UEFI, PIT, CSC, Samsung firmware
  or installable handset image is produced. **Never flash these outputs.**
  Building ath11k is insufficient to power up the Wi-Fi chip, and the upstream
  tree still lacks the required charging path. Review [board evidence](research/kernel.md).

## Optional Android-side smoke test

`make health` compiles a static ELF and runs the RAM check via QEMU user mode.
It does not contact ADB. On one authorized, matching stock phone only, run

```sh
python3 tools/phone.py probe
python3 tools/handset_test.py
# Optional low-duty observation for an hour
umask 077
python3 tools/handset_test.py --samples 61 --interval 60 >.local/stock-hour.jsonl
```

The second command rebuilds the ELF from this checkout. It creates a private
temporary directory under `/data/local/tmp`, uploads only the executable,
verifies its digest, runs as the ADB shell user and removes the file and
directory on exit. Keep USB attached. A lost connection or killed host process
can interrupt cleanup. Inspect only the reported test directory after
reconnecting. Do not run this script from an untrusted checkout.

`r8q-health` prints JSON. Unreadable sensors are null. Battery temperature is
in tenths of a degree Celsius, CPU/SoC thermal zones in millidegrees and
voltage in microvolts. `--check` fills and checks 4 MiB of volatile RAM once.
Elapsed microseconds include allocation and verification. Do not interpret
the result as sustainable memory bandwidth. The sample count, host elapsed
time and Android Wi-Fi association indication are added by the test runner.
This cannot verify the mainline drivers or connectivity after a reboot.
Analyze the trace using the [diagnostics guide](diagnostics.md).

## Early diagnostics and the headless DT experiment

Both `make dtb` and `make kernel` produce the upstream DTB and a separate
`.local/work/kernel/sm8250-samsung-r8q-headless.dtb`. The
[GPL-2.0-only derivative](../kernel/sm8250-samsung-r8q-headless.dts) includes
the pinned upstream DTS at build time. Its only changes disable the ADSP, CDSP
and SLPI nodes and remove their firmware-name properties. Keep remote processor
memory reserved. This avoids depending on unredistributed firmware during
early diagnostics. Validate possible power and temperature dependencies
before using it on hardware. PCIe0 stays disabled.

`make initramfs` creates `.local/work/early.cpio.gz`. The kernel's
`gen_init_cpio` fixes timestamps, owners and device nodes without root. The
[init script](../kernel/init) mounts virtual filesystems, attempts read-only
pstore access, checks for UFS, USB controllers and power supplies, emits a
health record on the console and stops. It offers no network service, writable
shell or real root filesystem. Automatic poweroff is for QEMU only. The
kernel and BusyBox are GPL-licensed. Keep this generated archive local.

See the [QEMU crash and recovery test](diagnostics.md) for the separate pstore experiment.
